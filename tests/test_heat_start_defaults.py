"""Explicit Heat On enables every zone; later adjustments remain in effect."""

import pytest
from conftest import status_with

from custom_components.svago.controller import ControlError
from custom_components.svago.memory_protocol import MemoryProfile
from custom_components.svago.protocol import Status, checksum

# Initial status in the owner's rc2 diagnostic: heat Off and all zones Off.
ZERO_ZONE_STATUS = bytes.fromhex("7E010200100000000E10000000000000000000020000000000337E")


@pytest.fixture
async def heat_start_chair(chair):
    yield chair
    await chair.controller.cancel_active()


def install_zone_feedback(chair, *, retain_zones=False):
    """Model the observed refusal of Heat On with all three zones Off."""
    chair.feedback = False

    async def write(packet):
        before = chair.controller.status
        await chair.write(packet)
        raw = bytearray(packet)
        raw[1:3] = b"\x01\x02"
        raw[18] = 0
        if raw[19] == 0x8F:
            raw[19] = before.raw[19]
        if retain_zones and packet[5] == 0 and packet[19] == 1:
            raw[20:23] = before.raw[20:23]
        if raw[19] == 1 and raw[20:23] == b"\x00\x00\x00":
            raw[19] = 2
        for index in range(13, 17):
            if raw[index] >= 0x80:
                raw[index] = before.raw[index]
        raw[25] = checksum(raw)
        chair.controller.accept_status(Status(bytes(raw)))

    chair.controller._write = write


@pytest.mark.parametrize("zones", [(0, 0, 0), (1, 0, 2), (3, 3, 3)])
@pytest.mark.parametrize("continuous", [False, True])
def test_heat_start_packet_sets_high_preserves_massage_and_context(zones, continuous):
    before = status_with(
        heat=False,
        massage=4,
        positions=(4, 5, 6, 7),
        **{
            "5": 0x11,
            "8": 0x1C,
            "9": 0x20,
            "10": 0x13,
            "18": 2,
            "20": zones[0],
            "21": zones[1],
            "22": zones[2],
            "23": 0x12,
            "24": 0x34,
        },
    )
    packet = before.heat_start_command(continuous=continuous)
    assert packet[:6] == bytes.fromhex("7E0201001000")
    assert packet[6:8] == before.raw[6:8]
    assert packet[8:10] == (b"\x2a\x30" if continuous else b"\x1c\x20")
    assert packet[10:13] == before.raw[10:13]
    assert packet[13:17] == b"\xff" * 4
    assert packet[17:23] == bytes((4, 0, 1, 3, 3, 3))
    assert packet[23:25] == before.raw[23:25]
    assert packet[25] == checksum(packet) and packet[26] == 0x7E
    assert before.raw[20:23] == bytes(zones)


async def test_diagnostic_zero_zone_massage_then_heat_starts_without_timeout(heat_start_chair):
    chair = heat_start_chair
    chair.controller.accept_status(Status(ZERO_ZONE_STATUS))
    install_zone_feedback(chair)
    await chair.controller.set_massage("Gentle")
    assert chair.controller.status.heat is False
    assert chair.controller.status.raw[20:23] == b"\x00" * 3
    await chair.controller.set_heat(True)
    assert len(chair.writes) == 4  # One wake and one action for each function.
    assert chair.writes[-1][20:23] == b"\x03" * 3
    assert chair.controller.status.heat is True
    assert chair.controller.status.massage == "Gentle"
    assert chair.controller.timer_preferences == {"heat": True, "massage": True}
    assert chair.controller.heat_renewal_diagnostics["active"]
    assert chair.controller.massage_renewal_diagnostics["active"]
    assert chair.controller.last_heat_request["outcome"] == "confirmed"


@pytest.mark.parametrize("zones", [(0, 0, 0), (1, 0, 2), (3, 3, 3)])
@pytest.mark.parametrize("already_on", [False, True])
async def test_every_explicit_heat_on_resets_all_zones_high(heat_start_chair, zones, already_on):
    chair = heat_start_chair
    chair.controller.accept_status(
        status_with(heat=already_on, **dict(zip(("20", "21", "22"), zones, strict=True)))
    )
    await chair.controller.set_heat(True)
    assert len(chair.writes) == 2
    assert chair.writes[0][20:23] == bytes(zones)  # Wake retains live settings.
    assert chair.writes[1][20:23] == b"\x03" * 3
    assert chair.controller.status.raw[20:23] == b"\x03" * 3
    assert chair.controller.status.timer_minutes("heat") == 180


@pytest.mark.parametrize("minutes", [0, 60, 120, 180])
async def test_deferred_heat_start_sets_high_and_preserves_finite_massage(
    heat_start_chair, minutes
):
    chair = heat_start_chair
    seconds = minutes * 60
    chair.controller.accept_status(
        status_with(
            heat=False,
            massage=2,
            **{"6": 3, "7": 0x84, "8": seconds >> 8, "9": seconds & 255, "20": 0, "21": 0, "22": 0},
        )
    )
    install_zone_feedback(chair)
    await chair.controller.set_heat(True)
    assert len(chair.writes) == 2
    assert chair.writes[-1][6:8] == b"\x03\x84"
    assert chair.writes[-1][17] == 2
    assert chair.writes[-1][20:23] == b"\x03" * 3
    assert chair.controller.status.timer_minutes("heat") == (minutes or 60)
    assert chair.controller.heat_renewal_diagnostics["outcome"] == "deferred_massage"
    assert chair.controller.heat_renewal_diagnostics["active"]
    assert not chair.controller.massage_renewal_diagnostics["active"]


@pytest.mark.parametrize("finite_massage", [False, True])
async def test_heat_on_requires_confirmation_of_all_high_zones(heat_start_chair, finite_massage):
    chair = heat_start_chair
    chair.controller.accept_status(
        status_with(heat=False, massage=2 if finite_massage else 0, **{"20": 1, "21": 0, "22": 2})
    )
    install_zone_feedback(chair, retain_zones=True)
    with pytest.raises(ControlError, match="did not confirm"):
        await chair.controller.set_heat(True)
    assert chair.controller.status.heat is True  # On alone is insufficient.
    assert chair.controller.status.raw[20:23] == bytes((1, 0, 2))
    assert len(chair.writes) == 2  # No retry of a partly applied action.
    assert chair.controller.last_heat_request["outcome"] == "failed"
    assert not chair.controller.heat_renewal_diagnostics["active"]


async def test_adjustments_survive_renewal_and_timer_selection_until_next_on(heat_start_chair):
    chair = heat_start_chair
    await chair.controller.set_heat(True)
    await chair.controller.set_heat_level("backrest", "Low")
    await chair.controller.set_heat_level("seat", "Off")
    await chair.controller.set_heat_level("footrest", "Medium")
    assert chair.controller.status.raw[20:23] == bytes((1, 0, 2))
    assert await chair.controller._renew_heat_once(
        chair.controller._generation, chair.controller._heat_session
    )
    assert chair.writes[-1][20:23] == bytes((1, 0, 2))
    await chair.controller.set_heat_continuous()
    assert chair.writes[-1][20:23] == bytes((1, 0, 2))
    await chair.controller.set_heat(True)
    assert chair.controller.status.raw[20:23] == b"\x03" * 3


async def test_heat_off_clears_custom_levels(heat_start_chair):
    chair = heat_start_chair
    chair.controller.accept_status(status_with(**{"20": 0, "21": 1, "22": 2}))
    await chair.controller.set_heat(False)
    assert chair.writes[-1][19:23] == bytes((2, 0, 0, 0))
    assert chair.controller.status.heat is False


@pytest.mark.parametrize("continuous", [False, True])
async def test_memory_recall_keeps_saved_zone_levels_after_heat_start(heat_start_chair, continuous):
    chair = heat_start_chair
    profile = MemoryProfile.from_status(
        status_with(heat=True, **{"20": 1, "21": 0, "22": 2}),
        heat_continuous=continuous,
    )
    await chair.controller.set_heat(True)
    assert chair.controller.status.raw[20:23] == b"\x03" * 3
    await chair.controller.recall_memory(1, profile)
    assert chair.controller.status.raw[20:23] == bytes((1, 0, 2))
    assert chair.controller.heat_continuous is continuous
    assert chair.controller.status.heat is True
