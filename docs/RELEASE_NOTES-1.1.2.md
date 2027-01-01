# Svago Motion Mastery 1.1.2

Makes heat and massage startup consistent, restores eligible Continuous massage
renewal after reconnecting, and clears heat zones when stopping or returning home.
Requires Home Assistant **2026.10.0** or newer.

## Changes since 1.1.1

- **Continuous on every start:** selecting any non-Off massage mode or turning
  Heat on selects and saves Continuous. This includes changing modes, repeating
  the same mode or sending Heat On while already running. A failed save blocks
  the start. For a finite session, start first and then choose its timer; the next
  start returns to Continuous.
- **Massage recovery:** after an HA restart, reload or Bluetooth reconnect,
  resume renewal when saved Continuous and the first fresh status identify an
  already-running 45-minute massage. Renew that mode immediately, then every
  40 minutes. Recovery sends no wake or movement command and never starts idle
  massage. Off, changed settings or an intervening control can discard recovery.
- **Clear heat defaults:** Heat On sets all three zones High. Adjust them
  afterward; renewals retain those adjustments. Heat Off stops heat and sets
  all zones Off, with fresh confirmation from the chair.
- **Independent massage:** starting or renewing Continuous massage keeps heat
  explicitly Off when it is already Off, and retains heat settings while On.
- **Complete Home reset:** Return to neutral preserves the native Home command,
  then clears remaining zone levels after stable neutral feedback. It sends no
  wake command and confirms the reset before running the latest waiting control.
  Stop remains immediate; failed or cancelled Home requests discard waiting work.

Memories, entity identities and movement timing are unchanged. Fresh installations
start with all three memory slots empty. Memory recalls use their saved settings;
ZGR and Lay flat retain their native finite timers. Heat renewal still requires
an explicit start after reconnection.

## Install or upgrade

Install the released version through Marketplace/HACS, adding
`roweboat123/svago-home-assistant` as a custom **Integration** repository if needed.
For a manual installation, replace `/config/custom_components/svago` with the
archive's `custom_components/svago` folder. Restart Home Assistant and wait for
**Connection status → Ready**.

Keep the existing integration entry and Home Assistant storage to preserve saved
memories and timer choices. Existing automations are not changed automatically.
Automations needing finite durations or different heat levels should set them
**after** the start action.

## Validation

The owner confirmed heat/massage behavior and that Return to neutral leaves every
heat zone Off while the wired controller stays off. The stable runtime retains
rc5 behavior and passed **1,492 tests** on each of Home
Assistant **2026.10.0** and **2026.12.4**, plus Ruff checks.

Earlier evidence includes an 88-minute massage run with two renewals and initial
restart recovery renewals. Sustained massage renewal after restart, indefinite
operation and independent heat-countdown preservation remain unconfirmed. See the
[validation record](https://github.com/roweboat123/svago-home-assistant/blob/1.1.2/VALIDATION.md) and [automation guide](https://github.com/roweboat123/svago-home-assistant/blob/1.1.2/docs/AUTOMATIONS.md).
