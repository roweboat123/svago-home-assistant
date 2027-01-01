# Svago Motion Mastery 1.1.2rc3 — local test build

Turn Heat on in Home Assistant to start all three heat zones at High with
Continuous selected. Adjust individual zones afterward as needed. This candidate
requires Home Assistant 2026.10.0 or newer and has not been published. Version
1.1.1 remains the latest stable release.

## Changes since 1.1.2rc2

- Every HA Heat On action sets backrest, seat and footrest heat to High. This also
  applies when an automation sends On or heat is already running.
- Individual zone adjustments remain available after starting. Automatic renewal,
  choosing Continuous in the heat timer selector and Heat Off retain those
  settings. The next explicit Heat On resets all three zones to High.
- Retain rc2's automatic Continuous selection and save-before-start behavior.
  A failed save blocks the start. A finite timer chosen after starting applies
  to the current session; the next explicit start returns to Continuous.

The owner confirmed that rc2 selected Continuous and showed Running when massage
was started directly in HA. Heat On then failed with all three zones set to Off.
Enabling Backrest heat at Low allowed Heat On to succeed while massage continued.
The new default removes that separate zone-selection step from Heat On.

Memory recall retains saved zone levels and timer choices. Native presets retain
their captured settings. Movement timing, entity identities and preference
storage are unchanged. Heat renewal still defers during finite or unmanaged
massage and still requires an explicit start after reconnection. Selecting
Continuous while heat is off only remembers the choice; it does not start heat.

## Install or upgrade locally

Replace `/config/custom_components/svago` with the supplied archive's
`custom_components/svago` folder, restart Home Assistant and wait for
**Connection status → Ready**. Keep the existing integration entry and HA storage
to preserve memories and timer choices. Fresh memory slots remain empty.

For an automation that needs different zone levels or a finite duration, place
those actions **after Heat On**. Existing automations are not edited automatically.

## Chair check

1. With Heat off and all three zones set to Off, turn Heat on. Confirm that
   backrest, seat and footrest heat show High, Heat stays On without an error,
   and the heat timer shows Continuous. Check this with Continuous massage running.
2. Lower or turn off individual zones. Confirm those adjustments remain in place.
   Turn Heat off and on again; all three zones should return to High.
3. With Continuous massage running, restart HA. After Ready, confirm that
   **Massage continuous status → Running** returns without another mode selection.
   Observe at least 50 minutes after reconnection and export diagnostics while
   still running, or immediately if it stops before another command.

The all-High startup default remains pending a physical chair check. Earlier
evidence confirms one 88-minute massage run with renewals at 40 and 80 minutes,
plus one initial rc1 recovery renewal captured shortly after startup. Sustained
renewal after restart and independent heat-countdown preservation remain
unconfirmed. See the [validation record](../VALIDATION.md) for automated checks
and the limits of the physical evidence.
