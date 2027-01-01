"""Return to neutral clears retained heat zones before releasing queued controls."""

import asyncio

import pytest
from conftest import status_with
from test_home import CAPTURED_HOME, HomeChair, assert_home_with_zone_reset

from custom_components.svago import controller as controller_module
from custom_components.svago.controller import CommandSuperseded, ControlError


class PendingZoneReset(HomeChair):
    """Native Home reports neutral; the ordinary Heat Off acknowledgment is held."""

    def __init__(self):
        super().__init__()
        self.cleanup_written = asyncio.Event()
        self.cleanup_dispatched_at = None
        self.tasks = []
        self.on_sleep = self.report

    def launch(self, action):
        task = asyncio.create_task(action)
        self.tasks.append(task)
        return task

    async def write(self, payload):
        cleanup = payload[13:17] == b"\xff" * 4 and payload[20:23] == bytes(3)
        if not cleanup:
            await super().write(payload)
            return
        self.cleanup_dispatched_at = self.time
        feedback = self.feedback
        self.feedback = False
        try:
            await super().write(payload)
        finally:
            self.feedback = feedback
        self.cleanup_written.set()

    async def start_cleanup(self):
        task = self.launch(self.controller.return_home())
        await asyncio.wait_for(self.cleanup_written.wait(), 1)
        return task

    def confirm(self, **changes):
        fields = {"20": 0, "21": 0, "22": 0} | changes
        self.report(**fields)


@pytest.fixture
async def home_chair():
    chair = HomeChair()
    yield chair
    await chair.controller.cancel_active()


@pytest.fixture
async def pending_reset():
    chair = PendingZoneReset()
    try:
        yield chair
    finally:
        for task in chair.tasks:
            task.cancel()
        await asyncio.gather(*chair.tasks, return_exceptions=True)
        await chair.controller.cancel_active()


async def test_zone_cleanup_waits_for_full_stable_home_and_does_not_wake(home_chair):
    chair = home_chair
    writes = []
    chair.on_write = lambda packet: writes.append((chair.time, packet))

    def feedback():
        chair.report(
            positions=(0, 0, 0, 1) if chair.time < 3 else (0, 0, 0, 0),
            **{"20": 1, "21": 0, "22": 1},
        )
        if chair.time < 5:
            assert chair.writes == [CAPTURED_HOME]

    chair.on_sleep = feedback
    await chair.controller.return_home()

    assert_home_with_zone_reset(chair)
    assert writes[0] == (0, CAPTURED_HOME)
    assert writes[1][0] >= 5
    assert chair.controller.last_activation is None
    reset = chair.controller.last_home_request["heat_zone_reset"]
    before = bytes.fromhex(reset["status_before_hex"])
    assert before[20:23] == b"\x01\x00\x01"
    assert chair.writes[1][6:13] == before[6:13]  # Timer and option fields survive.
    assert reset["status_after_hex"] == chair.controller.status.raw.hex().upper()


async def test_already_off_zones_need_no_additional_command(home_chair):
    chair = home_chair
    chair.on_sleep = lambda: chair.report(**{"20": 0, "21": 0, "22": 0})
    await chair.controller.return_home()
    assert chair.writes == [CAPTURED_HOME]
    assert chair.time >= 2
    assert chair.controller.last_activation is None
    reset = chair.controller.last_home_request["heat_zone_reset"]
    assert reset["outcome"] == "not_needed"
    assert "command_hex" not in reset


async def test_cleanup_cannot_complete_from_cached_matching_status(pending_reset):
    chair = pending_reset
    home = await chair.start_cleanup()
    sequence = chair.controller._status_sequence
    chair.controller.status = status_with(
        positions=(0, 0, 0, 0), heat=False, massage=0, **{"20": 0, "21": 0, "22": 0}
    )
    chair.controller._updated.set()
    await asyncio.sleep(0)
    assert not home.done() and chair.controller._status_sequence == sequence
    assert chair.controller.last_home_request["heat_zone_reset"]["outcome"] == "waiting_for_status"
    chair.controller.accept_status(chair.controller.status)
    await asyncio.wait_for(home, 1)
    assert_home_with_zone_reset(chair)


@pytest.mark.parametrize(
    "partial",
    [{"20": 1}, {"21": 2}, {"22": 3}, {"heat": True}, {"massage": 1}, {"positions": (0, 0, 0, 1)}],
    ids=["backrest", "seat", "footrest", "master_heat", "massage", "position"],
)
async def test_partial_cleanup_feedback_keeps_home_and_latest_action_waiting(
    pending_reset, partial
):
    chair = pending_reset
    home = await chair.start_cleanup()
    old = chair.launch(chair.controller.set_heat_level("footrest", "Low"))
    await asyncio.sleep(0)
    latest = chair.launch(chair.controller.set_heat_level("footrest", "High"))
    await asyncio.sleep(0)
    chair.confirm(**partial)
    await asyncio.sleep(0)
    assert not home.done() and not latest.done()
    assert len(chair.writes) == 2
    chair.confirm()
    await asyncio.wait_for(asyncio.gather(home, latest), 1)
    with pytest.raises(CommandSuperseded):
        await old
    assert len(chair.writes) == 3
    assert chair.writes[-1][22] == 3
    assert chair.controller.last_home_request["heat_zone_reset"]["outcome"] == "confirmed"
    assert chair.controller.last_home_request["outcome"] == "reported_neutral"
    assert chair.controller.last_activation is None


async def test_unacknowledged_cleanup_fails_once_and_discards_queued_action(pending_reset):
    chair = pending_reset
    home = await chair.start_cleanup()
    queued = chair.launch(chair.controller.set_heat_level("footrest", "High"))
    await asyncio.sleep(0)
    assert chair.controller.status.raw[20:23] == b"\x02" * 3
    with pytest.raises(ControlError, match="did not confirm all heat zones Off"):
        await home
    with pytest.raises((ControlError, CommandSuperseded)):
        await queued
    reset = chair.controller.last_home_request["heat_zone_reset"]
    assert reset["outcome"] == "failed"
    assert "not resent" in reset["error"]
    assert chair.writes.count(chair.writes[1]) == 1
    assert all(packet[13:17] == b"\x80" * 4 for packet in chair.writes[2:])
    chair.confirm()
    await asyncio.sleep(0)
    assert chair.controller.last_home_request["outcome"] == "failed"
    assert not any(packet[22] == 3 for packet in chair.writes)


async def test_cleanup_transport_failure_is_not_retried(home_chair):
    chair = home_chair
    chair.on_sleep = chair.report
    chair.fail_at = 2
    with pytest.raises(ControlError, match="Bluetooth write failed"):
        await chair.controller.return_home()
    trace = chair.controller.last_home_request
    assert trace["outcome"] == "failed"
    assert trace["heat_zone_reset"]["outcome"] == "failed"
    assert chair.writes.count(chair.writes[1]) == 1
    assert all(packet[13:17] == b"\x80" * 4 for packet in chair.writes[2:])
    assert chair.controller.last_activation is None


@pytest.mark.parametrize("interrupt", ["stop", "cancel", "disconnect", "stale"])
async def test_cleanup_interruption_discards_pending_action_without_replay(
    pending_reset, interrupt
):
    chair = pending_reset
    home = await chair.start_cleanup()
    pending = chair.launch(chair.controller.step_position(3, 1))
    await asyncio.sleep(0)
    if interrupt == "stop":
        await chair.controller.stop_movement()
    elif interrupt == "cancel":
        home.cancel()
    elif interrupt == "disconnect":
        chair.controller.set_connected(False)
    else:
        chair.time += 4
        chair.controller._updated.set()
    results = await asyncio.wait_for(asyncio.gather(home, pending, return_exceptions=True), 1)
    assert isinstance(results[0], (ControlError, CommandSuperseded, asyncio.CancelledError))
    assert isinstance(results[1], (ControlError, CommandSuperseded))
    assert chair.controller.last_home_request["heat_zone_reset"]["outcome"] in {
        "failed",
        "cancelled",
    }
    assert chair.writes.count(chair.writes[1]) == 1
    assert all(packet[13:17] == b"\x80" * 4 for packet in chair.writes[2:])
    before = list(chair.writes)
    chair.controller.set_connected(True)
    chair.confirm()
    await asyncio.sleep(0)
    assert chair.writes == before


async def test_transient_out_of_bounds_cleanup_report_cannot_be_erased_by_valid_report(
    pending_reset,
):
    chair = pending_reset
    home = await chair.start_cleanup()
    queued = chair.launch(chair.controller.set_heat_level("footrest", "High"))
    await asyncio.sleep(0)
    chair.confirm(positions=(100, 0, 0, 0))
    chair.confirm()
    with pytest.raises(ControlError, match="Unexpected Home position feedback"):
        await home
    with pytest.raises((ControlError, CommandSuperseded)):
        await queued
    assert chair.controller.last_home_request["heat_zone_reset"]["outcome"] == "failed"
    assert all(packet[13:17] == b"\x80" * 4 for packet in chair.writes[2:])


async def test_overall_home_deadline_during_cleanup_discards_queued_action(
    pending_reset, monkeypatch
):
    chair = pending_reset
    monkeypatch.setattr(controller_module, "HOME_MAX_SECONDS", 0.02)
    monkeypatch.setattr(controller_module, "HOME_STABLE_SECONDS", 0.0005)
    monkeypatch.setattr(controller_module, "HOME_POLL_SECONDS", 0.0001)
    chair.controller._feedback_timeout = 1
    home = await chair.start_cleanup()
    queued = chair.launch(chair.controller.set_heat_level("footrest", "High"))
    await asyncio.sleep(0)
    with pytest.raises(
        ControlError, match="heat zones Off were not confirmed before the time limit"
    ):
        await home
    with pytest.raises((ControlError, CommandSuperseded)):
        await queued
    trace = chair.controller.last_home_request
    assert trace["outcome"] == "failed"
    assert trace["heat_zone_reset"]["outcome"] == "failed"
    assert chair.writes.count(chair.writes[1]) == 1
    assert all(packet[13:17] == b"\x80" * 4 for packet in chair.writes[2:])
