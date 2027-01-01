# Svago Motion Mastery 1.1.2rc4 — local test build

Heat Off now sets backrest, seat and footrest heat to Off together. Heat On
continues to set all three zones High with Continuous selected. Continuous
massage commands also keep heat explicitly Off when the chair reports it Off.
This candidate requires Home Assistant 2026.10.0 or newer and has not been published. Version
1.1.1 remains the latest stable release.

## Changes since 1.1.2rc3

- Every explicit HA Heat Off action stops master heat and sets all three heat
  zones to Off in the same command, including when master heat is already Off.
- Require fresh chair feedback confirming both master heat Off and all three
  zone levels Off before reporting success. Heat Off does not wake the controller.
- Keep heat explicitly Off during Continuous massage starts, renewals and restart
  recovery when the chair reports heat Off. Retain existing heat settings when
  heat is already On.
- Retain Heat On's all-High and Continuous defaults. Adjust individual zones
  afterward as needed; automatic renewal and timer-only Continuous selection
  retain those adjustments until the next explicit Heat On or Off.
- Retain the saved timer choice when stopping heat. Memory recall keeps its
  saved zone levels, and native presets keep their captured settings.

The rc3 diagnostic confirmed successful all-High Heat On. Its later Heat Off
stopped master heat but retained the High zone levels, matching the owner's
reported display behavior. This build adds the requested Off zone reset.
Physical-control reports are still shown as received; they do not trigger an
automatic zone reset or additional command.

The owner later reported the main Heat switch turning On when starting massage.
The available diagnostic ends before that event, so the exact cause is not
established. This candidate uses an explicit Off value for heat in that state;
its physical result still needs confirmation.

Movement timing, entity identities and preference storage are unchanged. Heat
renewal still defers during finite or unmanaged massage and requires an explicit
start after reconnection. Selecting Continuous while heat is off only remembers
the choice; it does not start heat.

## Install or upgrade locally

Replace `/config/custom_components/svago` with the supplied archive's
`custom_components/svago` folder, restart Home Assistant and wait for
**Connection status → Ready**. Keep the existing integration entry and HA storage
to preserve memories and timer choices. Fresh memory slots remain empty.

For an automation that needs different zone levels or a finite duration, place
those actions **after Heat On**. Existing automations are not edited automatically.

## Chair check

1. Turn Heat on. Confirm all three zones show High and the heat timer shows
   Continuous. Change one zone to Low or Medium if desired.
2. Turn Heat off. Confirm Heat is Off and all three zone controls show Off,
   without an error. If Continuous massage is running, it should keep running.
3. With Heat Off, select a massage mode or change to another mode. Confirm Heat
   and all three zones stay Off while massage runs.
4. Turn Heat on again. Confirm all three zones return to High with Continuous.
   Select another massage mode and confirm Heat stays On with those zone levels.

The longer massage restart check remains outstanding: with Continuous massage
running, restart HA, wait for Ready and confirm **Massage continuous status →
Running** returns without another mode selection. Observe at least 50 minutes
after reconnection. Export diagnostics while still running, or immediately if
it stops before another command.

The new Off zone reset and massage heat-state fix still need a physical chair
check. Earlier evidence confirms one 88-minute massage run and initial recovery renewals, but not
sustained renewal after restart or independent heat-countdown preservation.
See the [validation record](../VALIDATION.md) for automated checks and evidence.
