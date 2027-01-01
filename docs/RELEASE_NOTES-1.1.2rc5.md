# Svago Motion Mastery 1.1.2rc5 — local test build

Return to neutral now clears all three heat zones after the chair finishes its
native Home operation. The exact captured Home command is unchanged.

This candidate requires Home Assistant 2026.10.0 or newer and has not been
published. Version 1.1.1 remains the latest stable release. The planned 1.1.2
release is paused for a physical check of this Home change.

## Changes since 1.1.2rc4

- After two seconds of stable neutral feedback with master heat and massage Off,
  clear any remaining heat-zone levels with a separate Heat Off command. No wake
  command is sent. Skip this extra command when all zones already report Off.
- Require fresh feedback confirming neutral positions, master heat Off, massage
  Off and all three zones Off before completing Home or running the latest
  waiting control.
- Keep Stop immediate. Cancellation, failure, stale feedback, disconnect or
  unload discard waiting work without replaying it later.
- Retain rc4's Heat Off all-zone reset, all-High Heat On defaults and explicit
  heat-Off behavior during Continuous massage when heat is already Off.

The owner confirmed rc4's heat and massage behavior, then reported that Return
to neutral left heat-zone selections enabled. The captured native Home command
includes backrest Low, seat Off and footrest Low while master heat is Off.
This candidate adds the separate reset after Home reaches stable neutral.

Memories, entity identities, timer preferences and movement timings are
unchanged. Native preset settings are retained. Heat renewal still requires an
explicit start after reconnection.

## Install or upgrade locally

Replace `/config/custom_components/svago` with the supplied archive's
`custom_components/svago` folder, restart Home Assistant and wait for
**Connection status → Ready**. Check diagnostics for `1.1.2rc5`. Keep the existing
integration entry and HA storage to preserve memories and timer choices. Fresh
memory slots remain empty.

## Chair check

1. With the chair partly reclined and Heat on, press Return to neutral and let it
   finish. Confirm neutral position, Heat and Massage Off, all three zones Off,
   and no error.
2. Confirm the wired controller's display stays off after Home finishes. The
   new follow-up sends no wake command, but its effect on controller power has
   not yet been physically verified. The diagnostic power state is an estimate.
3. Repeat Home and queue a movement request. Confirm it runs after Home and the
   zone reset finish. Check that Stop interrupts Home and cancels a waiting
   request, and that a fresh movement press works afterward.

Export diagnostics before another command if the zone reset fails or the wired
controller wakes. See the [Home test guide](HOME-TEST.md) for details.

The longer Continuous massage restart check remains outstanding. Earlier
evidence confirms one 88-minute massage run and initial recovery renewals,
but not sustained renewal after restart or independent heat-countdown
preservation. The owner's rc4 confirmation does not establish a 50-minute
post-restart run. See the [validation record](../VALIDATION.md).
