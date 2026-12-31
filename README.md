# Lights Simulator (English version)

<img src="custom_components/lights_simulator/brand/logo.png" alt="Lights Simulator" width="300">

This is an English translation of [akoonet-homeassistant/lights_simulator](https://github.com/akoonet-homeassistant/lights_simulator) by [@JeromeRoseau](https://github.com/JeromeRoseau). The behavior is unchanged, except that settings of the original's hand-made predecessor can no longer be imported. The interface, entities, settings and code are in English. For the French version, use the original project.

Presence simulation for Home Assistant: while the house is empty, Lights Simulator randomly turns your lights on and off in the evening (and optionally in the morning), so it looks like someone is home.

## ⚠️ Disclaimer

- **Use at your own risk.** This project is provided "as is", without any warranty. It turns lights on and off while you are away. It does not guarantee any protection against burglary and does not replace an alarm.
- **Liability.** The author accepts no liability for any bug, failure, data loss or other damage related to its use.
- **Independent project.** The author is not affiliated with Home Assistant. This project is neither endorsed nor supported by its developers.
- **Compatibility.** An update of Home Assistant may stop the project from working. Read the release notes before updating.

## Features

- **Trigger**: alarm (choose which states count as "away") or a helper (`input_boolean`), switch or binary sensor (away when on or off), every selected person away, or either one, with a delay before the house is considered empty.
- **Modes**: Off, Auto, Forced.
- **Evening window**: starts at sunset ± minutes, at a fixed time, or when outdoor light drops below a threshold; ends at an average time ± a random variation drawn each evening; selectable days.
- **Morning window** (optional): starts at an average time ± a random variation drawn each morning; ends at sunrise ± minutes, at a fixed time, or when light rises above a threshold; selectable days.
- **Profiles**: up to 10 profiles set how long a light stays on, how long it then stays off, and when it takes part. Every light follows its own profile.
- **Random brightness** (optional, for dimmable lights): each time a light turns on, its brightness is drawn within a range you set.
- **Per-light illuminance sensor** (optional): if the room is already lit, leave it off and try again later, switch it on anyway, or run an action (script, scene, automation) instead; optional early switch-off when the room becomes lit.
- **Minimum and maximum** number of lights on at the same time. To keep the minimum, the light whose turn is next comes on early, or a light stays on longer.
- **Lights already on** (optional): lights that are on when the simulation starts can be controlled too, instead of being left alone.
- **Optional actions** when the simulator switches a light on or off.
- **Gradual end of evening**: each light goes off 1 to 5 minutes before the end of its period, never all at once.
- **Coming home at night**: the simulator's lights go off, except those marked "keep on" when it is dark.
- **Light check**: a light that does not confirm it switched on is set aside for a configurable time.
- **Resume after a Home Assistant restart**: each light keeps its switch-off time.
- **History**: a timeline of the last 24 hours shows when each light was on and whether the simulator turned it on.
- **Configuration backup**: named backups stored in Home Assistant (last 10), JSON file download and import, automatic safety copy before every restore.
- **Sidebar panel** "Lights Simulator", open to every user and removable from the sidebar, and **Lovelace card** showing when each lit light will switch off.

## Installation

Do not install this version alongside the French original: both use the same integration domain (`lights_simulator`).

### Coming from the French version or an earlier version of this fork

Settings, attributes and backup files use English names since version 2026.12.0. Older installations and backup files cannot be carried over: delete the integration in *Settings → Devices & services*, update, restart and add it again.

### HACS

Searching for "Lights Simulator" in HACS finds the French original. For the English version, add this repository as a custom repository:

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=gurkc006&repository=lights_simulator&category=integration)

1. In HACS, open the three-dot menu → *Custom repositories*, add `https://github.com/gurkc006/lights_simulator` with type *Integration*, then download it (or use the button above).
2. Restart Home Assistant.
3. *Settings → Devices & services → Add integration* → **Lights Simulator**.

### Manual

Copy `custom_components/lights_simulator` into the `custom_components` folder of your configuration, restart, then add the integration.

## Configuration

The setup flow asks what triggers Auto mode (alarm, people or either) and which lights to use.

Everything else is set in the **Lights Simulator** sidebar panel. Every Home Assistant user can change the settings, not only administrators.

| Tab | Content |
|---|---|
| Status | Status, mode, planned or actual start, drawn end time, current outdoor brightness (if a time window uses it), sunrise and sunset, lit lights with switch-off time, sidebar display, log |
| History | Timeline of the last 24 hours per light, also as a table. Uses Home Assistant's history |
| Time windows | Evening and morning windows: Sun / Fixed time / Brightness, average times and variation, days |
| Lights | One row per light; light form: profile, random brightness, light sensor, threshold, behavior if the room is lit, actions, coming home at night; Test button |
| Profiles | On time, pause, period in the evening and in the morning, counting toward the maximum; preview of the next periods |
| Rhythm | Trigger (alarm or switch, people), minimum and maximum number of simultaneous lights, control of lights that are already on, light check |
| Entities | The created entities with their state |
| Backup | Create, restore, download or delete a backup; download or import a file |

### Profiles

Each light repeats its own cycle: on for a random time, off for a random pause, and so on. The first light comes on within about 2 minutes, the others follow one after the other.

For the evening and for the morning, a profile applies during the *whole window*, a *custom* period, or not at all (*off*). A custom period starts and ends relative to the start or end of the window, or at a fixed time. Because it follows the randomly drawn end, "End of the window −25 min" is different every evening. A period may last longer than the window; the simulation then ends with the last period.

| Example | On | Pause | Evening | Counts toward the maximum |
|---|---|---|---|---|
| Hallway | 2–5 min | 45–120 min | whole window | yes |
| Almost always on | 90–180 min | 3–10 min | whole window | no |
| Bedside lamp | 25–35 min | 240 min | end −25 min until end +10 min | no |

Lights that do not count toward the maximum can always turn on and do not take a place from the others.

When updating from version 2026.12.1 or earlier, the former weights and the common rhythm are converted into profiles. The `number.…_weight` entities are removed.

### Alarm

While the alarm reports `pending` (entry delay) or `triggered`, the simulator keeps its previous state: a running simulation continues even if the alarm goes off. It stops when the alarm is disarmed.

## Screenshots

| | |
|---|---|
| **Status**<br>![Status](docs/screenshots/status.png) | **Time windows**<br>![Time windows](docs/screenshots/time-windows.png) |
| **Lights**<br>![Lights](docs/screenshots/lights.png) | **Light form**<br>![Light form](docs/screenshots/light-form.png) |
| **Rhythm**<br>![Rhythm](docs/screenshots/rhythm.png) | **Backup**<br>![Backup](docs/screenshots/backup.png) |
| **Profiles**<br>![Profiles](docs/screenshots/profiles.png) | **Profile form**<br>![Profile form](docs/screenshots/profile-form.png) |
| **History**<br>![History](docs/screenshots/history.png) | |
| **Entities**<br>![Entities](docs/screenshots/entities.png) | **Lovelace card**<br>![Card](docs/screenshots/card.png) |

*Rendered with test data; all entities are fictitious.*

## Entities

| Entity | Role |
|---|---|
| `select.lights_simulator_mode` | Mode: Off, Auto, Forced |
| `binary_sensor.lights_simulator_running` | Simulation running |
| `binary_sensor.lights_simulator_house_empty` | House empty (after the delay) |
| `binary_sensor.lights_simulator_time_window` | Inside a time window (evening or morning) |
| `sensor.lights_simulator_status` | Readable status |
| `sensor.lights_simulator_start` | Actual or planned start time |
| `sensor.lights_simulator_end_tonight` | End drawn for the evening (timestamp) |
| `sensor.lights_simulator_lights_on` | Lit lights and remaining time (attribute `lights`), handy for a badge |
| `sensor.lights_simulator_last_action` | Last log line (attribute `log`) |
| `sensor.lights_simulator_sunrise` | Today's sunrise (and tomorrow's once it has passed) |
| `sensor.lights_simulator_sunset` | Today's sunset (and tomorrow's once it has passed) |
| `switch.lights_simulator_<light>` | Light used by the simulator |
| `select.lights_simulator_<light>_profile` | Profile of the light |
| `binary_sensor.lights_simulator_<light>_room_lit` | Room already lit (only if a sensor is selected) |

`<light>` is the name of the light when it was added (for example `living_room`).

When you set the mode from YAML, put `"Off"` in quotes. Without them, YAML reads it as `false`:

```yaml
action: select.select_option
target:
  entity_id: select.lights_simulator_mode
data:
  option: "Off"
```

## Lovelace card

```yaml
type: custom:lights-simulator-card
```

The card shows the mode, status, start time, sun, each lit light with its switch-off time ("Kitchen until 15:04 · 38 min") and the last action. The "Open settings" button opens the panel.

Options: `title` (displayed title), `prefix` (if you renamed the entities; default `lights_simulator`). The card is loaded automatically, no resource to add.

## Removing Lights Simulator from the sidebar

Turn off **Show in sidebar** in the panel's *Status* tab, or **Show Lights Simulator in the sidebar** in *Settings → Devices & services → Lights Simulator → Configure*. The panel stays reachable:

- from *Settings → Devices & services → Lights Simulator*: the **Open Lights Simulator settings** link in the *Configure* dialog, or the **Visit** link of the Lights Simulator device;
- from the Lovelace card's "Open settings" button;
- at `/lights-simulator`.

To show it in the sidebar again, turn the switch back on in the panel or in *Configure*.

## Moving from a hand-made simulator

Lights Simulator never changes or removes your existing helpers and automations. After installing it, **disable your old simulation automations** so two simulators do not drive the same lights, then update your dashboards with the new entities.

## License

[MIT](LICENSE). Original author: [@JeromeRoseau](https://github.com/JeromeRoseau).
