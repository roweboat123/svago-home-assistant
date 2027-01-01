# Svago Motion Mastery 1.1.2rc2 — local test build

Start massage or heat through Home Assistant with Continuous selected
automatically. This makes direct HA controls and automations use the same start
policy, without requiring a separate Continuous-selection step. Requires Home
Assistant 2026.10.0 or newer.

This candidate is for local testing and has not been published. Version 1.1.1
remains the latest stable release.

## Changes since 1.1.2rc1

- Each non-Off HA massage-mode selection selects Continuous for massage. This
  includes changing between modes or selecting the same mode again.
- Each HA Heat On action selects Continuous for heat, including when heat is
  already on.
- A finite timer chosen after the start applies to that session. The next HA
  massage-mode selection or Heat On action returns to Continuous. Automations
  that need a finite session should set the timer after the start action.
- Save the Continuous choice before any wake/start command. If saving fails, the
  start is blocked. Existing choices and new/missing preference defaults are
  unchanged on load; a new explicit HA start applies the policy. Loading
  preferences or sending Off does not turn a function on or select Continuous.

Memory recall retains the profile's saved timers and Continuous choices. ZGR and
Lay flat retain their native finite settings. Movement timing and entity
identities are unchanged. Heat renewal can still defer while finite or unmanaged
massage runs; the Continuous choice does not guarantee an immediate 180-minute
heat setting in that case.

## Recovery after restart

The candidate retains rc1's recovery of an already-running Continuous massage.
The connection's first usable status must report an active mode with a 45-minute
timer and Continuous must be selected. After complete Bluetooth setup, recovery
renews the current mode immediately, then uses the usual 40-minute interval.
It sends no wake command or movement target. An observed Off stays off; initial
finite/unknown timers and invalidated pending recovery are skipped.

An external 45-minute massage selected while HA was offline is indistinguishable
from the interrupted Continuous session while that saved choice remains selected.
It can also qualify for recovery. Heat renewal still requires an explicit start
after reconnection.

## Install or upgrade locally

Replace `/config/custom_components/svago` with the supplied archive's
`custom_components/svago` folder. Restart Home Assistant and wait for
**Connection status → Ready**.

Keep the existing Svago integration entry and HA storage to preserve saved
memories and timer choices. Fresh installations start with all three memory slots
empty. Existing automations are not edited automatically; a finite-timer action
before a start must be moved after it to retain finite operation.

## Chair check

1. Choose a massage mode directly in HA without first selecting Continuous.
   Confirm **Massage timer → Continuous** and **Massage continuous status → Running**.
   Change modes, then select a finite duration and choose another mode: each
   new mode selection should return the timer to Continuous.
2. Start heat, select a finite heat duration, then turn heat Off and On again.
   Confirm that the timer returns to Continuous. Choose a finite duration after
   the start and confirm it remains selected until the next Heat On action.
3. With Continuous massage running, reload Svago or restart HA. After **Ready**,
   check that renewal returns to **Running** without another mode selection.
   Leave it running for more than 45 minutes after recovery and export diagnostics
   while still running, or immediately if it stops before another command.
4. Turn both functions Off and reload Svago. Confirm that neither turns on.

The new start defaults need physical validation. A prior rc1 diagnostic captured
about 36 seconds after startup confirmed one automatic recovery renewal sent
immediately after Ready; sustained operation after restart remains unconfirmed.
The separate 1.1.1 run lasted 88 minutes with renewals at 40 and 80 minutes. Neither observation
establishes indefinite operation or independent heat-countdown preservation.

See the [validation record](../VALIDATION.md) for candidate check status and the
historical results for rc1 and 1.1.1.
