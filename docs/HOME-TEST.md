# Home and direction controls — 1.1.2

Return to neutral keeps the exact native Home command. After the chair reports
stable neutral positions with heat and massage Off, HA clears any remaining
heat-zone levels without sending a wake command. It waits for confirmation
before completing Home or running the latest waiting control.

The owner confirmed that this finishing step clears all zones and leaves the
wired controller off. Version 1.1.2 retains that tested behavior.

## Install

1. Extract `svago-home-assistant-1.1.2.zip` and replace
   `/config/custom_components/svago` with the archive's `custom_components/svago`
   folder. Keep the existing integration entry and Home Assistant storage to
   preserve memories and preferences; do not delete and recreate the entry.
2. Restart Home Assistant. Disconnect nRF Connect and keep the Bluetooth remote
   off so Home Assistant can connect.
3. Wait for **Connection status → Ready** and check that diagnostics report
   `1.1.2`.

## Check Home on your installation

1. Start with the chair partly reclined and Heat on. Massage may also be running.
   Press **Return to neutral** and let it finish without another control.
2. Confirm the chair returns to neutral, Heat and Massage show Off, and all three
   heat zones show Off. The wired controller's display should remain off. HA
   should stay connected and show no error.
3. Repeat Home, then choose a movement control while Home is running. Confirm
   that latest request runs only after Home and its heat-zone reset finish.
4. Repeat Home with a waiting movement request, then press **Stop movement**.
   Confirm Stop interrupts it, the waiting request does not run, and a fresh
   movement press works.

If the zone reset reports an error or the wired controller wakes after Home,
export diagnostics before sending another control. The wired-controller entity
is an estimate; neutral positions and heat feedback do not independently verify
controller power.

## Using direction buttons

Isolated direction presses retain these fixed command durations without
extending them to wait for a reported position increment:

| Axis | Pulse |
| --- | --- |
| Headrest | 0.5 seconds |
| Backrest | 0.3 seconds |
| Seat | 0.5 seconds |
| Footrest | 0.5 seconds |

The owner confirmed the headrest and footrest adjustment in rc14; these timings
are unchanged from stable 1.1.1. A direction button sends a short adjustment and
releases automatically. Let an isolated press finish before choosing another
direction or axis. The pulse specifies a command duration, not an angle or
position increment. An observed endpoint is a quiet no-op.

Stop, reversal and replacement controls retain their interruption behavior.
Repeated presses in the same direction join one burst with a three-second cap.
The earlier timing checks do not need repeating for this Home zone change.

## Retained Home evidence and behavior

The owner confirmed these rc8 cases on the development chair:

- Footrest raise chosen during Home waits until Home completes, then runs.
- Memory 3 chosen once during Home waits and recalls the saved position.
- Choosing Headrest followed by Footrest during Home runs only the Footrest choice.
- Stop during Home cancels a waiting Memory 3.
- A fresh Footrest raise works after that Stop without another Home.

The rc5 confirmation covered all zones Off and the wired controller staying
off. Queued controls and Stop were not explicitly retested in that confirmation;
automated checks cover the added finishing step. Earlier checks do not establish
every control, startup path or chair firmware. Repeated Home joins the current operation and clears a waiting choice.
Stop interrupts Home and discards the waiting action. Home failure, timeout,
stale feedback, disconnect or unload discard waiting actions without replaying
them later.

The first foreground wake after HA Home retains the separate 0.25-second interval
and requires a fresh report afterward, with a 3.25-second default maximum wait.
Physical controller or remote Off does not itself arm the interval; startup
reliability through that path remains unresolved. **Wired controller (estimated)**
is an action-based estimate, not measured power feedback.

For automation recall, use `svago.recall_memory` after Ready; see
[automation guidance](AUTOMATIONS.md). Keep saved slots unchanged. The
[validation record](../VALIDATION.md) preserves earlier physical evidence and
remaining Continuous timing limits.
