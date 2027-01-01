"""Explicit Heat Off clears every zone without changing other comfort choices."""

import asyncio

import pytest
from conftest import status_with
from test_massage_recovery import connect_with, wait_until

from custom_components.svago.controller import CommandSuperseded, ControlError
from custom_components.svago.memory_protocol import MemoryProfile
from custom_components.svago.protocol import MASSAGE_MODES, Status, checksum

# Owner's rc3 diagnostic immediately before the final Heat Off action.
HIGH_ZONE_STATUS = bytes.fromhex("7E01020010000A8C2A300000000000000001000103030300000E7E")
# Final status in that diagnostic: master heat Off with saved High levels.
OFF_WITH_HIGH_ZONES = bytes.fromhex("7E01020010000A8C2A300000000000000001000203030300000F7E")


@pytest.fixture
async def heat_off_chair(chair):
    yield chair
    await chair.controller.cancel_active()


async def test_diagnostic_heat_off_clears_zones_in_one_packet_without_wake(heat_off_chair):
    chair = heat_off_chair
    before = Status(HIGH_ZONE_STATUS)
    chair.controller.accept_status(before)
    chair.controller.restore_timer_preferences({"heat": True, "massage": True})
    await chair.controller.set_heat(False)
    assert chair.writes == [bytes.fromhex("7E02010010000A8C2A30000000FFFFFFFF0100020000000000027E")]
    assert chair.controller.status.raw == bytes.fromhex(
        "7E01020010000A8C2A30000000000000000100020000000000067E"
    )
    assert chair.controller.last_activation is None
    assert chair.controller.timer_preferences == {"heat": True, "massage": True}
    assert chair.controller.last_heat_request["outcome"] == "confirmed"


@pytest.mark.parametrize("zones", [(0, 0, 0), (1, 0, 2), (3, 3, 3)])
@pytest.mark.parametrize("already_off", [False, True])
async def test_heat_off_clears_all_zones_even_when_master_already_off(
    heat_off_chair, zones, already_off
):
    chair = heat_off_chair
    before = status_with(
        heat=not already_off,
        massage=4,
        positions=(4, 5, 6, 7),
        **dict(zip(("20", "21", "22"), zones, strict=True)),
    )
    chair.controller.accept_status(before)
    await chair.controller.set_heat(False)
    assert len(chair.writes) == 1
    packet = chair.writes[0]
    assert packet[:6] == bytes.fromhex("7E0201001000")
    assert packet[6:13] == before.raw[6:13]
    assert packet[13:17] == b"\xff" * 4
    assert packet[17:23] == bytes((4, 0, 2, 0, 0, 0))
    assert packet[23:25] == before.raw[23:25]
    assert packet[25] == checksum(packet) and packet[26] == 0x7E
    assert chair.controller.status.positions == before.positions
    assert chair.controller.status.raw[20:23] == b"\x00" * 3
    assert chair.controller.status.heat is False


@pytest.mark.parametrize("confirm_zones", [False, True])
async def test_heat_off_needs_fresh_zero_zone_feedback_without_retry(heat_off_chair, confirm_zones):
    chair = heat_off_chair
    before = Status(HIGH_ZONE_STATUS)
    chair.controller.accept_status(before)
    chair.feedback = False

    async def write(packet):
        await chair.write(packet)
        raw = bytearray(before.raw)
        raw[19] = 2  # Master heat acknowledges Off but zone levels stay High.
        raw[25] = checksum(raw)
        chair.controller.accept_status(Status(bytes(raw)))
        if confirm_zones:
            raw[20:23] = b"\x00" * 3
            raw[25] = checksum(raw)
            asyncio.get_running_loop().call_soon(chair.controller.accept_status, Status(bytes(raw)))

    chair.controller._write = write
    if confirm_zones:
        await chair.controller.set_heat(False)
        assert chair.controller.status.raw[20:23] == b"\x00" * 3
        assert chair.controller.last_heat_request["outcome"] == "confirmed"
    else:
        with pytest.raises(ControlError, match="did not confirm"):
            await chair.controller.set_heat(False)
        assert chair.controller.status.raw[20:23] == b"\x03" * 3
        assert chair.controller.last_heat_request["outcome"] == "failed"
    assert len(chair.writes) == 1
    assert chair.controller.status.heat is False
    assert not chair.controller.heat_renewal_diagnostics["active"]


async def test_heat_off_interrupts_pending_on_without_later_high_packet(heat_off_chair):
    chair = heat_off_chair
    await chair.controller.set_massage("Gentle")
    entered, release = asyncio.Event(), asyncio.Event()
    original_write = chair.controller._write

    async def blocked_write(packet):
        if packet[5] == 0 and packet[19:23] == bytes((1, 3, 3, 3)):
            entered.set()
            await release.wait()
        await original_write(packet)

    chair.controller._write = blocked_write
    pending = asyncio.create_task(chair.controller.set_heat(True))
    try:
        await asyncio.wait_for(entered.wait(), 1)
        await chair.controller.set_heat(False)
        with pytest.raises(CommandSuperseded):
            await pending
        count = len(chair.writes)
        release.set()
        await asyncio.sleep(0)
        assert len(chair.writes) == count
        assert chair.writes[-1][19:23] == bytes((2, 0, 0, 0))
        assert chair.controller.status.heat is False
        assert chair.controller.status.raw[20:23] == b"\x00" * 3
        assert chair.controller.massage_renewal_diagnostics["active"]
        assert not chair.controller.heat_renewal_diagnostics["active"]
    finally:
        release.set()
        if not pending.done():
            pending.cancel()
        await asyncio.gather(pending, return_exceptions=True)


async def test_passive_heat_off_keeps_reported_levels_without_writes(heat_off_chair):
    chair = heat_off_chair
    chair.controller.accept_status(status_with(heat=False, **{"20": 3, "21": 1, "22": 0}))
    assert chair.controller.status.raw[20:23] == bytes((3, 1, 0))
    assert chair.writes == []


async def test_memory_with_heat_off_restores_its_saved_levels(heat_off_chair):
    chair = heat_off_chair
    profile = MemoryProfile.from_status(status_with(heat=False, **{"20": 1, "21": 0, "22": 2}))
    await chair.controller.set_heat(False)
    assert chair.controller.status.raw[20:23] == b"\x00" * 3
    await chair.controller.recall_memory(1, profile)
    assert chair.controller.status.heat is False
    assert chair.controller.status.raw[20:23] == bytes((1, 0, 2))


def install_ambiguous_heat_marker_feedback(chair):
    """Exercise a firmware response where 8F can enable saved nonzero levels.

    This is a regression model for the reported symptom, not proof of a native
    packet interpretation. Explicit Off must not rely on that marker.
    """
    chair.feedback = False

    async def write(packet):
        before = chair.controller.status
        await chair.write(packet)
        raw = bytearray(packet)
        raw[1:3] = b"\x01\x02"
        if raw[19] == 0x8F:
            raw[19] = 1 if any(raw[20:23]) else before.raw[19]
        for index in range(13, 17):
            if raw[index] >= 0x80:
                raw[index] = before.raw[index]
        raw[25] = checksum(raw)
        chair.controller.accept_status(Status(bytes(raw)))

    chair.controller._write = write


@pytest.mark.parametrize("mode", MASSAGE_MODES[1:])
async def test_massage_start_keeps_diagnostic_heat_off_with_saved_high_zones(heat_off_chair, mode):
    chair = heat_off_chair
    before = Status(OFF_WITH_HIGH_ZONES)
    chair.controller.accept_status(before)
    install_ambiguous_heat_marker_feedback(chair)
    await chair.controller.set_massage(mode)
    assert len(chair.writes) == 2
    assert chair.writes[-1][19] == 2
    assert chair.writes[-1][8:10] == before.raw[8:10]
    assert chair.writes[-1][20:23] == before.raw[20:23]
    assert chair.controller.status.heat is False
    assert chair.controller.status.massage == mode


async def test_massage_renewal_keeps_heat_off_with_saved_high_zones(heat_off_chair):
    chair = heat_off_chair
    chair.controller.accept_status(Status(OFF_WITH_HIGH_ZONES))
    install_ambiguous_heat_marker_feedback(chair)
    await chair.controller.set_massage("Gentle")
    chair.writes.clear()
    assert await chair.controller._renew_massage_once(
        chair.controller._generation, chair.controller._massage_session
    )
    assert len(chair.writes) == 1
    assert chair.writes[0][19] == 2
    assert chair.writes[0][20:23] == b"\x03" * 3
    assert chair.controller.status.heat is False


async def test_massage_timer_continuous_keeps_heat_off_with_saved_high_zones(heat_off_chair):
    chair = heat_off_chair
    chair.controller.accept_status(Status(OFF_WITH_HIGH_ZONES))
    install_ambiguous_heat_marker_feedback(chair)
    await chair.controller.set_massage_continuous()
    assert len(chair.writes) == 1
    assert chair.writes[0][5] == 0 and chair.writes[0][19] == 2
    assert chair.controller.status.heat is False
    assert chair.controller.status.raw[20:23] == b"\x03" * 3


async def test_massage_recovery_keeps_heat_off_with_saved_high_zones(heat_off_chair):
    chair = heat_off_chair
    connect_with(chair, Status(OFF_WITH_HIGH_ZONES))
    install_ambiguous_heat_marker_feedback(chair)
    chair.controller.resume_massage_after_connection()
    await wait_until(lambda: chair.controller.massage_renewal_diagnostics["renewal_count"] == 1)
    assert len(chair.writes) == 1
    assert chair.writes[0][5] == 0 and chair.writes[0][19] == 2
    assert chair.controller.status.heat is False
    assert chair.controller.status.raw[20:23] == b"\x03" * 3
