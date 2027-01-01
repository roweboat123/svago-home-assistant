# Svago Motion Mastery for Home Assistant

Local Bluetooth control for Svago Motion Mastery chair.
Version **1.1.2**.

A compatible HA Bluetooth adapter or active Bluetooth proxy must be within range.

This is an independent community integration, not an official Svago product.
Support is based on the Motion Mastery protocol; compatibility with other Svago
controllers or firmware has not been established.

## What's new in 1.1.2

- Starting or changing a massage mode, or turning Heat on, selects **Continuous**
  every time. For a finite session, start first and then select a timer.
- **Heat On** sets backrest, seat and footrest heat to **High**. Adjust individual
  zones afterward; automatic renewals retain those adjustments.
- **Heat Off** stops heat and sets all three zones to **Off** together.
- Starting or renewing Continuous massage keeps heat Off when it is already Off.
- **Return to neutral** clears all three heat zones after the chair finishes
  returning home. HA confirms the reset before running the latest waiting control.
- Save the Continuous choice before sending the wake/start command; a failed
  save blocks the start.
- Resume Continuous massage renewal after a restart or reconnect when the saved
  choice and fresh chair feedback identify an already-running 45-minute massage.

The owner confirmed the heat/massage behavior and that Return to neutral clears
all zones while the wired controller stays off. Initial massage recovery renewals
have been recorded; sustained operation after a restart remains to be checked.
Heat renewal still requires an explicit start after reconnection.

Existing memories and stored timer choices are retained on upgrade/load; a later
HA massage-mode selection or Heat On action applies the new Continuous policy.
Fresh installations start with empty memory slots. See the
[release notes](docs/RELEASE_NOTES-1.1.2.md) for upgrade details and the
[validation record](VALIDATION.md) for tested behavior and remaining limits.

## Install and connect

Requires Home Assistant 2026.10.0 or newer.

### Install with Marketplace or HACS

Open **Marketplace** on Home Assistant 2026.11 or newer, or **HACS** on 2026.10.
If Svago Motion Mastery is not listed, add `roweboat123/svago-home-assistant` as a
custom **Integration** repository. Select the released version, install it and
restart Home Assistant. A GitHub release and catalog acceptance are separate steps.

To install manually, download the ZIP from [Releases](https://github.com/roweboat123/svago-home-assistant/releases), copy the `custom_components/svago` folder into `/config/custom_components/`, and restart Home Assistant.

### Connect your chair

1. Keep the chair powered on and turn off the Motion Mastery Bluetooth remote so Home Assistant can connect.
2. Follow the setup prompt if it opens. Otherwise, go to **Settings → Devices & services** and open the discovered Svago entry, or select **Add integration → Svago Motion Mastery** and enter your chair’s Bluetooth address.
3. Wait for **Connection status** to show **Ready**.

### Upgrading manually

Replace the `custom_components/svago` folder and restart Home Assistant. Keep the
existing Svago integration entry and Home Assistant storage to preserve entities,
saved memories and timer preferences. Do not delete and recreate the entry.
On a fresh install, Memory 1, Memory 2 and Memory 3 start empty.

## Controls

| Control | What it does |
| --- | --- |
| Headrest, backrest, seat and footrest position | Move toward a reported position |
| Headrest, backrest, seat and footrest direction buttons | Make a short adjustment |
| Lumbar inflate / deflate | Send a three-second adjustment, then release |
| Stop movement | Interrupt movement and discard older waiting adjustments |
| Heat | On sets all three zones High with Continuous; Off stops heat and sets all three zones Off |
| Backrest / seat / footrest heat | Adjust each zone after starting: Off, Low, Medium or High |
| Heat timer | 60, 120, 180 minutes or Continuous |
| Massage | Off, Gentle, Relax, Stretch, Wave or Vigorous |
| Massage timer | 15, 30, 45 minutes or Continuous |
| ZGR / Lay flat | Apply the captured native program |
| Return to neutral | Return home, stop heat/massage and Continuous renewal, then set all heat zones Off |
| Memory 1–3 | Recall a saved Home Assistant profile, or save while Set memory is on |
| Set memory | Arm one memory save |

**Return to neutral**, **Memory 1–3** and **Set memory** appear under
**Configuration**.
Other controls appear under **Controls**. The diagnostic sensors appear under
**Diagnostics**.

Direction buttons stop automatically. An isolated headrest, seat or footrest press
uses a fixed 0.5-second pulse; backrest uses a fixed 0.3-second pulse. No direction
button extends its pulse to wait for position progress. Repeating the same
direction extends one burst, with a three-second total cap. Stop, a reversal or
another adjustment takes over after releasing the old command.
A press at an observed limit quietly does nothing. Each press's physical
adjustment size depends on the chair's response and is not fixed.

Movement buttons, position sliders, lumbar adjustments, presets, memory recall,
Heat On and a non-Off massage selection activate the controller automatically
when needed. Saving a memory, changing heat levels or timers, Off commands and
Stop do not wake it. Automations can call the desired action after **Ready**.
Only the first wake after a Home command adds the settling period; reconnecting
or receiving status does not start a wake or replay an earlier action.

Sliders target whole reported positions; fractional targets have not been
established. Rescaling the displayed numbers would not add position precision.
Timed backrest and seat buttons provide short adjustment commands without
waiting for the next reported step; their physical adjustment size is not fixed.
Position ranges are the chair's observed raw units, not percentages: headrest
0–17, backrest 0–22, seat 0–40 and footrest 0–28. The chair may move the seat while
reclining the backrest; returning the backrest does not necessarily return the seat.
Lumbar has no established position feedback, so it remains buttons.

**ZGR and Lay flat also select Relax massage and heat with their captured timer
and zone settings.** They are full chair programs, not movement-only buttons.
They apply finite timers and exit Continuous.

**Return to neutral** returns the chair home, stops heat and massage, and leaves
all three heat zones Off. After the chair reports stable neutral positions, HA
clears any remaining zone levels without sending a wake command. It waits for
fresh confirmation before completing Home or running a waiting control.
Reported neutral positions do not independently measure controller power or
lumbar pressure. The diagnostic controller state is an estimate based on HA
actions. Movement, recall, presets and comfort/settings requests wait for Home
to complete, keeping only the latest request. Pressing Return to neutral again
joins the current Home and clears a waiting follow-up without resending Home.
**Stop movement** interrupts Home immediately and clears the waiting request.

## Continuous heat and massage

Choose a massage mode or turn Heat on in HA to start with **Continuous**. Each
non-Off massage selection resets its timer to Continuous, including a different
mode or the same mode again. Each Heat On action does the same for the heat timer.
These rules also apply when an automation calls those HA controls.

Heat On also sets **backrest, seat and footrest heat to High**. You can then
adjust or turn off individual zones. Automatic renewals retain those adjustments;
another Heat On action resets all three to High. Choosing Continuous from the
heat timer selector retains the current zone levels and does not turn on idle heat.
Heat Off stops heat and sets all three zone levels to Off.
An automation that needs different zone levels should set them after Heat On.

Starting or renewing Continuous massage keeps heat explicitly Off when the chair
reports it Off. If heat is already On, massage retains the existing heat settings.

For a finite session, start the function first, then select its desired duration.
The finite timer stops that function's Continuous renewal for the current session.
Its next HA massage-mode selection or Heat On action returns to Continuous. An
automation that needs a finite duration should therefore set the timer after its
start action.

Saved timer choices, including finite choices, are loaded as saved. Fresh
installations and missing preference files retain their previous finite defaults;
the Continuous policy applies when an explicit HA start runs. That choice is saved
before sending a wake/start command, and a failed save blocks the start. Loading
preferences does not turn a function on. Manually selecting Continuous while a
function is running starts managed renewal. Selecting it while the function is
off only remembers the choice. Memory recall uses its saved settings, and ZGR /
Lay flat retain their native finite timers.

| Function | Native duration | Renew after |
| --- | --- | --- |
| Heat | 180 minutes | 175 minutes |
| Massage | 45 minutes | 40 minutes |

Each renewal is one brief Bluetooth command. Home Assistant renews five minutes
before native expiry to allow time for a busy chair or delayed response. It does
not disable the chair's timer.

Use Heat Off or Massage Off to stop that function and its renewal. Off retains
the current timer choice; the next explicit HA start selects Continuous again.
Connection loss or a Home Assistant restart ends the running renewal session
but retains the stored choice.

After reconnecting, massage renewal can resume if **Continuous was selected** and
the connection's first usable status reports **massage already running with a
45-minute timer**. Recovery waits for Bluetooth setup to finish, renews the current
mode immediately because its remaining time is unknown, then uses the normal
40-minute interval. It sends no wake or movement target and preserves heat settings.
An Off, changed mode/timer/preset, or intervening control before recovery begins
discards that pending recovery. A first Off report followed by physical On does
not start a renewal session. Start the mode explicitly in HA when recovery is skipped.

An externally selected 45-minute massage while HA was offline cannot be
distinguished from the earlier Continuous session using the saved choice and
chair feedback. If Continuous remains selected, that already-running massage can
also qualify for recovery. For finite operation, choose a finite timer in HA
after starting the function.
Heat renewal still requires an explicit start after reconnecting. Neither function
is turned on automatically after an observed Off.

**Heat continuous status** and **Massage continuous status** show whether HA is
actually managing renewal. Their details explain why a session is waiting or stopped.
They describe renewal, not proof that heating or massage physically stopped.

| Status | Meaning |
| --- | --- |
| Not selected | A finite timer is selected |
| Waiting for start | Continuous is remembered; explicitly start the function |
| Starting | Preparing Continuous renewal |
| Running | Home Assistant is managing renewal |
| Waiting for massage | Heat renewal is deferred while finite or unmanaged massage runs |
| Stopped | Renewal cannot continue; see the reason in the sensor's details |

Heat renewal waits during finite or unmanaged massage because the shared command
could restart that massage's timer. Both can renew when both have active HA
Continuous sessions. Long deferral can allow heat's native timer to expire; HA
leaves it off. Missing feedback or a failed renewal ends the affected session,
and any still-running function remains subject to its last native timer.

Finite timer selectors display the configured duration, not a live countdown.
One 88-minute massage run with renewals at 40 and 80 minutes has been observed.
Later diagnostics confirmed initial automatic recovery renewals, rc2 direct HA
massage startup with Continuous and rc3 Heat On with all three zones High. The
owner confirmed Heat Off and Return to neutral clear all zones, massage keeps
heat Off, and the wired controller stays off after Home. Sustained renewal after
a restart, indefinite operation and independent heat-countdown preservation
still need physical validation; see the
[validation record](VALIDATION.md).

## Save and recall memories

These are independent Home Assistant profiles; they do not edit or synchronize
with the Bluetooth remote's memory slots.

1. Adjust the chair and choose its heat, massage and timer settings.
2. Let the chair settle, then turn on **Set memory**.
3. Press **Memory 1**, **Memory 2** or **Memory 3** to save that slot.
4. Set memory turns off automatically. With it off, press a Memory button to recall.

While Set memory is on, other user controls are disabled. Turn it off to cancel.
Saving requires fresh position feedback stable for two seconds and sends no chair
command. Controls unlock after the save completes or fails.

For automations, use **Recall saved memory** with exactly one Memory button
entity. Ordinary Memory button presses still save when Set memory is armed.
Existing `button.press` automations require an explicit change to the new action;
see [automation guidance](docs/AUTOMATIONS.md).

Profiles include positions, heat state/levels, massage mode, finite durations and
each function's Continuous choice. Recalling a profile restores those choices;
an off function remains off, with Continuous remembered for a later explicit start.
Active functions saved as Continuous begin managed renewal after successful recall.
Old profiles without the new choices retain their finite timers until saved again.

A newer memory selection replaces an older request; obsolete recalls do not queue
to run later. The chair may need time to stop and acknowledge the new target.
Stored profiles survive restarts and integration reloads. Deleting the integration
entry also deletes its stored profiles and timer preferences.

If a slot can't be read, saving another slot leaves it intact. Use **Set memory**
on the unreadable slot to replace it deliberately. If the saved data has an
unsupported structure, saving is blocked to protect the original data.

## Connection and troubleshooting

**Connection status → Ready** requires a live Bluetooth connection, notifications,
fresh usable chair status and capacity for the full command. It does not prove
that a motor moved. Controls become unavailable when this path is not ready.

**Wired controller (estimated)** records an estimate from HA actions:

| Estimate | Basis |
| --- | --- |
| On | A successful Home Assistant wake |
| Off | A successfully completed Home Assistant Return to neutral |
| Unknown | Connection not ready, restart/reconnect, lost or unusable status, or a wake/Home action in progress or incomplete |

The estimate is not restored after restarting. No actual controller-power field
has been verified, and physical controls or the Bluetooth remote can change the
controller without a detectable update to this estimate. It does not control
availability, skip wake commands or alter command timing.

- **After power returns:** the integration reconnects automatically. Keep the Motion
  Mastery Bluetooth remote off and wait for **Ready** before using the controls.
  Reconnection does not replay movement or turn on an Off function. Continuous
  massage renewal can resume for an already-running 45-minute session as described above.
- **Cannot connect:** confirm power, turn off the Motion Mastery Bluetooth remote,
  and check that HA has a connectable adapter or active Bluetooth proxy in range.
- **Request completed but no movement:** check the requested direction and position;
  a completed command does not prove physical travel. Download diagnostics if it repeats.
- **Last problem:** retained history of the latest failed or blocked action. Check
  its time; an old problem does not mean the current connection is broken.
- **Continuous is selected but inactive:** read its status sensor, restore the
  connection if needed, then explicitly start the function again.
- **A memory button is unavailable:** an empty slot becomes available as a save
  destination when Set memory is on.

Download diagnostics from the Svago device/integration page for connection details,
recent actions, position feedback and timer-renewal outcomes. This sends no command.
Review any logs before attaching them to a public issue.

## Optional startup automation

If an automation issues a chair command, it can first wait for **Ready**.
A generic example is provided in [Automation examples](docs/AUTOMATIONS.md).

## Development and license

See [Contributing](CONTRIBUTING.md), [Validation](VALIDATION.md),
[Release notes](CHANGELOG.md) and [Publishing](docs/PUBLISHING.md).
The Python software is MIT licensed. Third-party names and brand artwork remain
the property of their owners; see [NOTICE](NOTICE).
