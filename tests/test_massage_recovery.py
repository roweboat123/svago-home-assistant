"""Recover an already-running massage only after safe connection setup."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from conftest import status_with
from test_connection import Endpoint
from test_connection import transport as transport_fixture

from custom_components.svago import connection as connection_module
from custom_components.svago import controller as controller_module
from custom_components.svago.controller import ControlError
from custom_components.svago.protocol import HOME_COMMAND, Status, checksum

transport = transport_fixture


def active_status(**changes):
    """Use the nonzero selector and active mode from the reported session."""
    values = {"massage": 5, "heat": True, "6": 0x0A, "7": 0x8C, "10": 0x13}
    values.update(changes)
    return status_with(**values)


async def wait_until(predicate):
    async with asyncio.timeout(1):
        while not predicate():  # noqa: ASYNC110 - bounded fake-transport observation
            await asyncio.sleep(0.001)


@pytest.fixture
async def recovery_chair(chair):
    yield chair
    await chair.controller.cancel_active()


def connect_with(chair, status, *, selected=True):
    controller = chair.controller
    controller.restore_timer_preferences({"heat": True, "massage": selected})
    controller.set_connected(False)
    controller.set_connected(True)
    controller.accept_status(status)


def configure_endpoint(connection, endpoint, initial):
    """Echo only writes actually sent after setup, retaining observed heat."""
    current = initial

    async def subscribe(characteristic, callback):
        assert characteristic is endpoint.notify
        endpoint.callback = callback
        callback(characteristic, bytearray(current.raw))

    async def acknowledge(characteristic, payload, *, response):
        nonlocal current
        assert connection.controls_ready
        assert characteristic is endpoint.write
        assert response is False
        raw = bytearray(payload)
        raw[1:3] = b"\x01\x02"
        if raw[19] == 0x8F:
            raw[19] = current.raw[19]
        for offset in range(13, 17):
            if raw[offset] == 0xFF:
                raw[offset] = current.raw[offset]
        raw[25] = checksum(raw)
        current = Status(bytes(raw))
        endpoint.callback(endpoint.notify, bytearray(current.raw))

    endpoint.start_notify = AsyncMock(side_effect=subscribe)
    endpoint.write_gatt_char = AsyncMock(side_effect=acknowledge)


@pytest.fixture
async def recovery_transport(transport):
    connection, endpoint, connect = transport
    connection.controller.restore_timer_preferences({"heat": True, "massage": True})
    configure_endpoint(connection, endpoint, active_status())
    yield connection, endpoint, connect
    await connection.close()


@pytest.mark.parametrize("mode", range(1, 6))
@pytest.mark.parametrize("heat", [False, True])
async def test_recovery_immediately_renews_active_mode_without_wake_or_heat_start(
    recovery_chair, mode, heat
):
    chair = recovery_chair
    before = active_status(massage=mode, heat=heat, positions=(2, 3, 4, 5))
    connect_with(chair, before)
    await asyncio.sleep(0)
    assert chair.writes == []  # Status alone does not authorize setup-time writes.

    chair.controller.resume_massage_after_connection()
    await wait_until(lambda: chair.controller.massage_renewal_diagnostics["renewal_count"] == 1)

    assert len(chair.writes) == 1
    packet = chair.writes[0]
    assert packet[5] == 0
    assert packet[6:8] == before.raw[6:8]
    assert packet[8:13] == before.raw[8:13]
    assert packet[13:17] == b"\xff" * 4
    assert packet[17] == mode
    assert packet[18] == 0 and packet[19] == (0x8F if heat else 2)
    assert packet[20:25] == before.raw[20:25]
    assert chair.controller.status.heat is heat
    assert chair.controller.status.positions == before.positions
    assert chair.controller.massage_renewal_diagnostics["active"]
    assert not chair.controller.heat_renewal_diagnostics["active"]
    assert chair.controller.last_activation is None


@pytest.mark.parametrize(
    "first",
    [
        active_status(massage=0),
        active_status(**{"6": 3, "7": 0x84}),
        active_status(**{"6": 7, "7": 8}),
        active_status(**{"6": 0, "7": 1}),
    ],
    ids=["off", "15-minutes", "30-minutes", "unknown-timer"],
)
async def test_ineligible_first_status_cannot_recover_after_later_physical_start(
    recovery_chair, first
):
    chair = recovery_chair
    connect_with(chair, first)
    chair.controller.resume_massage_after_connection()
    chair.controller.accept_status(active_status())
    chair.controller.resume_massage_after_connection()
    await asyncio.sleep(0.01)
    assert chair.writes == []
    assert not chair.controller.massage_renewal_diagnostics["active"]
    assert chair.controller.massage_continuous


async def test_saved_finite_choice_never_adopts_an_existing_massage(recovery_chair):
    chair = recovery_chair
    connect_with(chair, active_status(), selected=False)
    chair.controller.resume_massage_after_connection()
    await asyncio.sleep(0.01)
    assert chair.writes == []
    assert not chair.controller.massage_renewal_diagnostics["active"]


@pytest.mark.parametrize(
    "interruption",
    [
        active_status(massage=0),
        active_status(massage=0xFE),
        active_status(**{"6": 7, "7": 8}),
        active_status(**{"10": 0x11}),
        active_status(massage=2),
    ],
    ids=["off", "unknown-mode", "finite-timer", "preset-selector", "mode-change"],
)
async def test_candidate_invalidated_before_readiness_does_not_return(recovery_chair, interruption):
    chair = recovery_chair
    connect_with(chair, active_status())
    chair.controller.accept_status(interruption)
    chair.controller.accept_status(active_status())
    chair.controller.resume_massage_after_connection()
    await asyncio.sleep(0.01)
    assert chair.writes == []
    assert not chair.controller.massage_renewal_diagnostics["active"]


async def test_unusable_initial_report_waits_for_first_usable_off(recovery_chair):
    chair = recovery_chair
    connect_with(chair, active_status(massage=0xFE))
    chair.controller.accept_status(active_status(massage=0))
    chair.controller.accept_status(active_status())
    chair.controller.resume_massage_after_connection()
    await asyncio.sleep(0.01)
    assert chair.writes == []


@pytest.mark.parametrize("unknown_heat", [0, 0xFE])
async def test_initial_decoded_off_disarms_even_when_heat_is_unknown(recovery_chair, unknown_heat):
    chair = recovery_chair
    before = active_status(massage=0, **{"19": unknown_heat})
    assert before.massage == "Off" and not before.usable
    connect_with(chair, before)
    chair.controller.accept_status(active_status())
    chair.controller.resume_massage_after_connection()
    await asyncio.sleep(0.01)
    assert chair.writes == []
    assert not chair.controller.massage_renewal_diagnostics["active"]


@pytest.mark.parametrize(
    "unknown",
    [active_status(massage=0xFE), active_status(**{"19": 0})],
    ids=["unknown-mode", "unknown-heat"],
)
async def test_unknown_initial_report_allows_first_usable_active_massage(recovery_chair, unknown):
    chair = recovery_chair
    connect_with(chair, unknown)
    assert not chair.controller.available
    assert chair.writes == []
    chair.controller.accept_status(active_status())
    chair.controller.resume_massage_after_connection()
    await wait_until(lambda: chair.controller.massage_renewal_diagnostics["renewal_count"] == 1)
    assert len(chair.writes) == 1
    assert chair.writes[0][5] == 0 and chair.writes[0][17] == 5


async def test_stale_candidate_is_not_sent_or_rearmed_by_late_status(recovery_chair):
    chair = recovery_chair
    connect_with(chair, active_status())
    chair.time += 4
    chair.controller.resume_massage_after_connection()
    chair.controller.accept_status(active_status())
    chair.controller.resume_massage_after_connection()
    await asyncio.sleep(0.01)
    assert chair.writes == []
    assert not chair.controller.massage_renewal_diagnostics["active"]


async def test_foreground_request_before_adoption_supersedes_candidate(recovery_chair):
    chair = recovery_chair
    connect_with(chair, active_status())
    await chair.controller.stop_movement()
    count = len(chair.writes)
    chair.controller.resume_massage_after_connection()
    await asyncio.sleep(0.01)
    assert len(chair.writes) == count
    assert not chair.controller.massage_renewal_diagnostics["active"]


async def test_duplicate_ready_calls_and_notifications_keep_one_worker(recovery_chair):
    chair = recovery_chair
    connect_with(chair, active_status())
    chair.controller.resume_massage_after_connection()
    worker = chair.controller._massage_renewal_task
    for _ in range(10):
        chair.controller.accept_status(active_status())
        chair.controller.resume_massage_after_connection()
    await wait_until(lambda: chair.controller.massage_renewal_diagnostics["renewal_count"] == 1)
    assert chair.controller._massage_renewal_task is worker
    assert len(chair.writes) == 1


async def test_off_then_on_before_first_write_cancels_recovery(recovery_chair):
    chair = recovery_chair
    connect_with(chair, active_status())
    chair.controller.resume_massage_after_connection()
    chair.controller.accept_status(active_status(massage=0))
    chair.controller.accept_status(active_status())
    await asyncio.sleep(0.01)
    assert chair.writes == []
    assert not chair.controller.massage_renewal_diagnostics["active"]


@pytest.mark.parametrize("action", ["off", "finite", "disconnect", "shutdown"])
async def test_newer_explicit_action_cancels_pending_recovery(recovery_chair, action):
    chair = recovery_chair
    controller = chair.controller
    connect_with(chair, active_status())
    controller.resume_massage_after_connection()
    worker = controller._massage_renewal_task
    if action == "off":
        await controller.set_massage("Off")
    elif action == "finite":
        await controller.set_timer("massage", 30)
    elif action == "disconnect":
        controller.set_connected(False)
    else:
        await controller.cancel_active()
    await asyncio.sleep(0.01)
    assert worker.done()
    assert not controller.massage_renewal_diagnostics["active"]
    if action == "off":
        assert len(chair.writes) == 1 and chair.writes[0][17] == 0
    elif action == "finite":
        assert len(chair.writes) == 1 and chair.writes[0][6:8] == b"\x07\x08"
    else:
        assert chair.writes == []


async def test_home_dispatch_cancels_recovery_before_native_travel(recovery_chair):
    chair = recovery_chair
    controller = chair.controller
    connect_with(chair, active_status())
    controller.resume_massage_after_connection()
    entered, release = asyncio.Event(), asyncio.Event()
    original_write = controller._write

    async def held_home(packet):
        if packet == HOME_COMMAND:
            entered.set()
            await release.wait()
        await original_write(packet)

    controller._write = held_home
    home = asyncio.create_task(controller.return_home())
    try:
        await entered.wait()
        assert not controller.massage_renewal_diagnostics["active"]
        assert chair.writes == []
    finally:
        home.cancel()
        release.set()
        await asyncio.gather(home, return_exceptions=True)


@pytest.mark.parametrize("lock", ["_settings_lock", "_transition"])
async def test_busy_recovery_defers_then_renews_once(recovery_chair, monkeypatch, lock):
    chair = recovery_chair
    monkeypatch.setattr(controller_module, "MASSAGE_DEFER_SECONDS", 0.001)
    connect_with(chair, active_status())
    async with getattr(chair.controller, lock):
        chair.controller.resume_massage_after_connection()
        await asyncio.sleep(0.01)
        assert chair.writes == []
        assert chair.controller.massage_renewal_diagnostics["active"]
    await wait_until(lambda: chair.controller.massage_renewal_diagnostics["renewal_count"] == 1)
    assert len(chair.writes) == 1


@pytest.mark.parametrize("failure", ["write", "feedback", "stale"])
async def test_failed_recovery_stops_without_retries_or_passive_restart(recovery_chair, failure):
    chair = recovery_chair
    connect_with(chair, active_status())
    if failure == "write":
        chair.fail_at = 1
    elif failure == "feedback":
        chair.feedback = False
    chair.controller.resume_massage_after_connection()
    if failure == "stale":
        chair.time += 4
    await wait_until(lambda: not chair.controller.massage_renewal_diagnostics["active"])
    assert chair.controller.massage_renewal_diagnostics["outcome"] == "renewal_failed"
    assert len(chair.writes) == (0 if failure == "stale" else 1)
    chair.feedback = True
    chair.controller.accept_status(active_status())
    chair.controller.resume_massage_after_connection()
    await asyncio.sleep(0.01)
    assert len(chair.writes) == (0 if failure == "stale" else 1)


async def test_connection_recovery_waits_for_completed_capacity_check(
    recovery_transport, monkeypatch
):
    connection, endpoint, _ = recovery_transport
    entered, release = asyncio.Event(), asyncio.Event()

    async def capacity_check(_client):
        entered.set()
        await release.wait()

    monkeypatch.setattr(connection, "_check_bluez_mtu", capacity_check)
    starting = asyncio.create_task(connection.start(monitor=False))
    try:
        await entered.wait()
        await asyncio.sleep(0.01)
        assert not connection.controls_ready
        endpoint.write_gatt_char.assert_not_awaited()
        release.set()
        await starting
        await wait_until(
            lambda: connection.controller.massage_renewal_diagnostics["renewal_count"] == 1
        )
        assert connection.controls_ready
        assert endpoint.write_gatt_char.await_count == 1
    finally:
        release.set()
        if not starting.done():
            starting.cancel()
        await asyncio.gather(starting, return_exceptions=True)


@pytest.mark.parametrize("unknown_heat", [0, 0xFE])
@pytest.mark.parametrize("stage", ["initial-status", "capacity-check"])
async def test_connection_preserves_decoded_off_during_setup(
    recovery_transport, monkeypatch, unknown_heat, stage
):
    connection, endpoint, _ = recovery_transport
    off = active_status(massage=0, **{"19": unknown_heat})
    entered, release = asyncio.Event(), asyncio.Event()
    if stage == "initial-status":
        configure_endpoint(connection, endpoint, off)
        initial_subscribe = endpoint.start_notify.side_effect

        async def subscribe(characteristic, callback):
            await initial_subscribe(characteristic, callback)
            callback(characteristic, bytearray(active_status().raw))

        endpoint.start_notify.side_effect = subscribe

    async def capacity_check(_client):
        entered.set()
        await release.wait()

    monkeypatch.setattr(connection, "_check_bluez_mtu", capacity_check)
    starting = asyncio.create_task(connection.start(monitor=False))
    try:
        await entered.wait()
        if stage == "capacity-check":
            endpoint.callback(endpoint.notify, bytearray(off.raw))
            endpoint.callback(endpoint.notify, bytearray(active_status().raw))
        endpoint.write_gatt_char.assert_not_awaited()
        release.set()
        await starting
        await asyncio.sleep(0.01)
        assert connection.controls_ready
        assert not connection.controller.massage_renewal_diagnostics["active"]
        endpoint.write_gatt_char.assert_not_awaited()
    finally:
        release.set()
        if not starting.done():
            starting.cancel()
        await asyncio.gather(starting, return_exceptions=True)


async def test_failed_setup_never_sends_recovery(recovery_transport, monkeypatch):
    connection, endpoint, _ = recovery_transport
    endpoint.write.max_write_without_response_size = 20
    monkeypatch.setattr(connection_module, "WRITE_SIZE_TIMEOUT", 0.01)
    with pytest.raises(ControlError, match="27 bytes"):
        await connection.start(monitor=False)
    endpoint.write_gatt_char.assert_not_awaited()
    assert not connection.controller.massage_renewal_diagnostics["active"]


async def test_recovery_write_failure_does_not_fail_setup_or_retry_connection(recovery_transport):
    connection, endpoint, connect = recovery_transport
    endpoint.write_gatt_char.side_effect = OSError("simulated write failure")
    await connection.start(monitor=False)
    await wait_until(
        lambda: connection.controller.massage_renewal_diagnostics["outcome"] == "renewal_failed"
    )
    await asyncio.sleep(0.01)
    assert connection.controls_ready
    assert connection.diagnostics()["last_setup_error"] is None
    assert connect.await_count == 1
    assert endpoint.write_gatt_char.await_count == 1


async def test_bluetooth_reconnect_recovers_once_on_new_transport(recovery_transport):
    connection, old, connect = recovery_transport
    await connection.start(monitor=False)
    await wait_until(
        lambda: connection.controller.massage_renewal_diagnostics["renewal_count"] == 1
    )
    old_worker = connection.controller._massage_renewal_task
    await connection._drop()
    newer = Endpoint()
    configure_endpoint(connection, newer, active_status())
    connect.return_value = newer
    await connection._connect()
    await wait_until(
        lambda: connection.controller.massage_renewal_diagnostics["renewal_count"] == 1
    )
    assert old_worker.done()
    assert old.write_gatt_char.await_count == 1
    assert newer.write_gatt_char.await_count == 1
    assert connection.controller.massage_renewal_diagnostics["active"]
    assert not connection.controller.heat_renewal_diagnostics["active"]
    old.is_connected = True
    old.callback(old.notify, bytearray(active_status(massage=0).raw))
    assert connection.controller.massage_renewal_diagnostics["active"]
