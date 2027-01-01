# Svago Motion Mastery 1.1.2rc1 — local test build

Restores Continuous massage renewal after an HA restart, integration reload or
Bluetooth reconnect while massage is still running. Previously, the Continuous
choice survived but the renewal worker did not, so the chair could stop when its
remaining native timer expired. Requires Home Assistant 2026.10.0 or newer.

This candidate is for local testing and has not been published. Version 1.1.1
remains the latest stable release.

## Changes since 1.1.1

- Recover renewal only when Continuous is selected and the connection's first
  usable status reports a known active massage mode with a 45-minute timer.
- Wait for fresh feedback and complete Bluetooth setup, renew the existing mode
  immediately, then keep the regular 40-minute schedule. Recovery sends no wake
  command or movement target and preserves heat settings.
- Skip an initial Off, finite 15/30-minute timer or unknown setting. An Off,
  mode/timer/preset change or intervening foreground control before recovery
  begins cancels that pending recovery. A later physical On does not revive it.
- Retain foreground-command priority and normal renewal deferral/cancellation.
  A failed recovery renewal stops its worker without failing connection setup or
  automatically replaying the write.

Heat renewal still needs an explicit start after reconnection. Movement timing,
saved memories and entity identities retain their existing behavior.

The chair does not identify whether a 45-minute massage was selected externally
while HA was offline. If Continuous remains selected, that already-running mode
can also qualify for recovery. Choose a finite timer in HA for finite operation.

## Install or upgrade locally

Replace `/config/custom_components/svago` with the supplied archive's
`custom_components/svago` folder. Restart Home Assistant and wait for
**Connection status → Ready**.

Keep the existing Svago integration entry and HA storage to preserve memories
and timer preferences. Do not delete and recreate the entry. Fresh installations
start with all three memory slots empty. Existing automations are not changed.

## Chair check

1. Select **Massage timer → Continuous**, then start the desired massage mode in
   HA. Confirm **Massage continuous status → Running**.
2. Reload Svago or restart HA while massage is still running. After **Ready**,
   check that renewal returns to **Running** without an extra massage-mode press.
3. Leave it running for more than 45 minutes after recovery. Download diagnostics
   while it is still running, or immediately if it stops before another command.
4. Turn massage Off and reload Svago once more. Confirm that massage stays off.

Physical restart/reload recovery remains pending. On 1.1.1, the owner observed
an 88-minute massage session with two renewals at 40 and 80 minutes. That run
supports the existing schedule on the development chair; it does not establish
indefinite operation or independent heat-countdown preservation.

See the [validation record](../VALIDATION.md) for the candidate's check status and
the previous release's automated results.
