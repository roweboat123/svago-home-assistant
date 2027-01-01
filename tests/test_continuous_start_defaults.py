"""Explicit new starts reset finite timers to Continuous after admission."""

import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from conftest import status_with
from test_home_handoff import held_home as held_home_fixture

from custom_components.svago.controller import CommandSuperseded, ControlError
from custom_components.svago.protocol import MASSAGE_MODES

held_home = held_home_fixture


@pytest.fixture
async def start_chair(chair):
    yield chair
    await chair.controller.cancel_active()


def start(controller, kind, mode="Gentle"):
    return controller.set_heat(True) if kind == "heat" else controller.set_massage(mode)


def report_timer(chair, kind, minutes, *, active=False):
    seconds = minutes * 60
    offset = 8 if kind == "heat" else 6
    chair.controller.accept_status(
        status_with(
            heat=active if kind == "heat" else False,
            massage=1 if active and kind == "massage" else 0,
            **{str(offset): seconds >> 8, str(offset + 1): seconds & 0xFF},
        )
    )


@pytest.mark.parametrize("mode", MASSAGE_MODES[1:])
@pytest.mark.parametrize("minutes", [0, 15, 30, 45])
@pytest.mark.parametrize("already_running", [False, True])
async def test_every_massage_mode_start_selects_continuous_from_native_timer(
    start_chair, mode, minutes, already_running
):
    chair = start_chair
    report_timer(chair, "massage", minutes, active=already_running)
    assert not chair.controller.massage_continuous
    await chair.controller.set_massage(mode)
    assert chair.controller.massage_continuous
    assert not chair.controller.heat_continuous
    assert chair.controller.status.massage == mode
    assert chair.controller.status.timer_minutes("massage") == 45
    assert chair.controller.massage_renewal_diagnostics["active"]
    assert len(chair.writes) == 2
    assert chair.writes[0][5] == 0x11
    assert chair.writes[1][5] == 0 and chair.writes[1][19] == 2


@pytest.mark.parametrize("minutes", [0, 60, 120, 180])
@pytest.mark.parametrize("already_running", [False, True])
async def test_heat_on_selects_continuous_from_native_timer(start_chair, minutes, already_running):
    chair = start_chair
    report_timer(chair, "heat", minutes, active=already_running)
    await chair.controller.set_heat(True)
    assert chair.controller.heat_continuous
    assert not chair.controller.massage_continuous
    assert chair.controller.status.heat is True
    assert chair.controller.status.timer_minutes("heat") == 180
    assert chair.controller.heat_renewal_diagnostics["active"]
    assert len(chair.writes) == 2
    assert chair.writes[0][5] == 0x11 and chair.writes[1][5] == 0
    assert chair.writes[1][17] == 0


@pytest.mark.parametrize("kind,finite", [("heat", 60), ("massage", 15)])
@pytest.mark.parametrize("turn_off", [False, True])
async def test_finite_override_applies_until_next_explicit_start(
    start_chair, kind, finite, turn_off
):
    chair = start_chair
    report_timer(chair, kind, 0)
    await start(chair.controller, kind)
    await chair.controller.set_timer(kind, finite)
    assert not getattr(chair.controller, f"{kind}_continuous")
    assert not getattr(chair.controller, f"{kind}_renewal_diagnostics")["active"]
    assert chair.controller.status.timer_minutes(kind) == finite
    if turn_off:
        await (
            chair.controller.set_heat(False)
            if kind == "heat"
            else chair.controller.set_massage("Off")
        )
    await start(chair.controller, kind)
    assert getattr(chair.controller, f"{kind}_continuous")
    assert getattr(chair.controller, f"{kind}_renewal_diagnostics")["active"]
    assert chair.controller.status.timer_minutes(kind) == (180 if kind == "heat" else 45)


@pytest.mark.parametrize("kind", ["heat", "massage"])
async def test_new_start_flushes_choice_before_wake_and_function_command(start_chair, kind):
    chair = start_chair
    report_timer(chair, kind, 0)
    events = []
    entered, release = asyncio.Event(), asyncio.Event()
    chair.controller._preferences_changed = lambda choices: events.append(("choice", dict(choices)))

    async def flush():
        events.append(("flush", None))
        entered.set()
        await release.wait()
        events.append(("saved", None))

    async def write(packet):
        assert events[-1][0] in {"saved", "write"}
        events.append(("write", packet))
        await chair.write(packet)

    chair.controller._preferences_flush = flush
    chair.controller._write = write
    task = asyncio.create_task(start(chair.controller, kind))
    try:
        await asyncio.wait_for(entered.wait(), 1)
        assert chair.writes == []
        assert events[0] == ("choice", {"heat": kind == "heat", "massage": kind == "massage"})
        release.set()
        await task
        assert [event for event, _ in events] == ["choice", "flush", "saved", "write", "write"]
    finally:
        release.set()
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize("kind", ["heat", "massage"])
async def test_failed_preference_save_prevents_any_hardware_command(start_chair, kind):
    chair = start_chair
    report_timer(chair, kind, 0)
    chair.controller._preferences_flush = AsyncMock(side_effect=OSError("save failed"))
    with pytest.raises(OSError, match="save failed"):
        await start(chair.controller, kind)
    assert chair.writes == []
    assert chair.controller.last_activation is None
    assert not getattr(chair.controller, f"{kind}_renewal_diagnostics")["active"]


@pytest.mark.parametrize("kind", ["heat", "massage"])
@pytest.mark.parametrize("interruption", ["off", "reconnect"])
async def test_interruption_during_preference_flush_prevents_late_start(
    start_chair, kind, interruption
):
    chair = start_chair
    report_timer(chair, kind, 0)
    entered, release = asyncio.Event(), asyncio.Event()

    async def flush():
        entered.set()
        await release.wait()

    chair.controller._preferences_flush = flush
    pending = asyncio.create_task(start(chair.controller, kind))
    try:
        await asyncio.wait_for(entered.wait(), 1)
        assert chair.writes == []
        if interruption == "off":
            await (
                chair.controller.set_heat(False)
                if kind == "heat"
                else chair.controller.set_massage("Off")
            )
        else:
            chair.controller.set_connected(False)
            chair.controller.set_connected(True)
            report_timer(chair, kind, 0)
        release.set()
        await asyncio.gather(pending, return_exceptions=True)
        assert chair.controller.last_activation is None
        assert not getattr(chair.controller, f"{kind}_renewal_diagnostics")["active"]
        if interruption == "off":
            # Foreground cancellation retains its existing release packet,
            # followed by the requested Off. Neither packet can start a function.
            assert len(chair.writes) == 2
            assert chair.writes[0][13:17] == b"\x80" * 4
            assert chair.writes[1][13:17] == b"\xff" * 4
            assert all(packet[5] == 0 for packet in chair.writes)
            assert all(packet[19] == 2 and packet[17] == 0 for packet in chair.writes)
        else:
            assert chair.writes == []
    finally:
        release.set()
        if not pending.done():
            pending.cancel()
        await asyncio.gather(pending, return_exceptions=True)


@pytest.mark.parametrize("kind,minutes", [("heat", 120), ("massage", 30)])
async def test_finite_timer_queued_during_start_save_remains_latest_choice(
    start_chair, kind, minutes
):
    chair = start_chair
    report_timer(chair, kind, 0)
    entered, release = asyncio.Event(), asyncio.Event()

    async def flush():
        entered.set()
        await release.wait()

    chair.controller._preferences_flush = flush
    pending = asyncio.create_task(start(chair.controller, kind))
    finite = None
    try:
        await asyncio.wait_for(entered.wait(), 1)
        finite = asyncio.create_task(chair.controller.set_timer(kind, minutes))
        await asyncio.sleep(0)
        assert not finite.done() and chair.writes == []
        release.set()
        await asyncio.gather(pending, finite)
        assert not getattr(chair.controller, f"{kind}_continuous")
        assert not getattr(chair.controller, f"{kind}_renewal_diagnostics")["active"]
        assert chair.controller.status.timer_minutes(kind) == minutes
    finally:
        release.set()
        tasks = [task for task in (pending, finite) if task is not None]
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


@pytest.mark.parametrize("kind", ["heat", "massage"])
@pytest.mark.parametrize("selected", [False, True])
async def test_cancelled_start_behind_settings_lock_preserves_choices_and_worker(
    start_chair, kind, selected
):
    chair = start_chair
    report_timer(chair, kind, 0)
    if selected:
        await start(chair.controller, kind)
    before = chair.controller.timer_preferences
    worker = getattr(chair.controller, f"_{kind}_renewal_task")
    writes = len(chair.writes)
    saved = Mock()
    chair.controller._preferences_changed = saved
    async with chair.controller._settings_lock:
        pending = asyncio.create_task(start(chair.controller, kind))
        await asyncio.sleep(0)
        assert not pending.done()
        assert chair.controller.timer_preferences == before
        assert getattr(chair.controller, f"_{kind}_renewal_task") is worker
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
    saved.assert_not_called()
    assert chair.controller.timer_preferences == before
    assert getattr(chair.controller, f"_{kind}_renewal_task") is worker
    assert len(chair.writes) == writes


@pytest.mark.parametrize("kind", ["heat", "massage"])
async def test_superseded_start_waiting_for_home_never_changes_choices(held_home, kind):
    chair = held_home
    chair.controller.restore_timer_preferences({"heat": False, "massage": False})
    home = await chair.start_home()
    saved = Mock()
    chair.controller._preferences_changed = saved
    older = chair.launch(start(chair.controller, kind))
    await asyncio.sleep(0)
    assert chair.controller.timer_preferences == {"heat": False, "massage": False}
    newer = chair.launch(chair.controller.set_heat_level("backrest", "High"))
    await asyncio.sleep(0)
    chair.release.set()
    await asyncio.wait_for(asyncio.gather(home, newer), 1)
    with pytest.raises(CommandSuperseded):
        await older
    saved.assert_not_called()
    assert chair.controller.timer_preferences == {"heat": False, "massage": False}
    assert not chair.controller.heat_renewal_diagnostics["active"]
    assert not chair.controller.massage_renewal_diagnostics["active"]
    assert chair.controller.last_activation is None


@pytest.mark.parametrize("kind", ["heat", "massage"])
@pytest.mark.parametrize("selected", [False, True])
async def test_off_retains_selection_and_passive_on_never_defaults_to_continuous(
    start_chair, kind, selected
):
    chair = start_chair
    chair.controller.restore_timer_preferences({"heat": selected, "massage": selected})
    report_timer(chair, kind, 0)
    await (
        chair.controller.set_heat(False) if kind == "heat" else chair.controller.set_massage("Off")
    )
    assert chair.controller.timer_preferences == {"heat": selected, "massage": selected}
    assert chair.controller.last_activation is None
    writes = len(chair.writes)
    report_timer(chair, kind, 180 if kind == "heat" else 45, active=True)
    await asyncio.sleep(0)
    assert len(chair.writes) == writes
    assert not getattr(chair.controller, f"{kind}_renewal_diagnostics")["active"]


@pytest.mark.parametrize("kind", ["heat", "massage"])
async def test_unavailable_start_does_not_change_saved_choice(start_chair, kind):
    chair = start_chair
    chair.time += 4
    before = chair.controller.timer_preferences
    with pytest.raises(ControlError, match="Fresh chair status"):
        await start(chair.controller, kind)
    assert chair.controller.timer_preferences == before
    assert chair.writes == []
