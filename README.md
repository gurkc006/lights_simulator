# Lights Simulator (English version)

<img src="custom_components/lights_simulator/brand/logo.png" alt="Lights Simulator" width="300">

This is an English translation of [akoonet-homeassistant/lights_simulator](https://github.com/akoonet-homeassistant/lights_simulator) by [@JeromeRoseau](https://github.com/JeromeRoseau). The behavior is unchanged; the interface, entities, settings and code are in English. For the French version, use the original project.

Presence simulation for Home Assistant: while the house is empty, Lights Simulator randomly turns your lights on and off in the evening (and optionally in the morning), so it looks like someone is home.

## ⚠️ Disclaimer

- **Use at your own risk.** This project is provided "as is", without any warranty. It turns lights on and off while you are away. It does not guarantee any protection against burglary and does not replace an alarm.
- **Liability.** The author accepts no liability for any bug, failure, data loss or other damage related to its use.
- **Independent project.** The author is not affiliated with Home Assistant. This project is neither endorsed nor supported by its developers.
- **Compatibility.** An update of Home Assistant may stop the project from working. Read the release notes before updating.

## Features

- **Trigger**: alarm (choose which states count as "away"), every selected person away, or either one, with a delay before the house is considered empty.
- **Modes**: Off, Auto, Forced.
- **Evening window**: starts at sunset ± minutes, at a fixed time, or when outdoor light drops below a threshold; ends at an average time ± a random variation drawn each evening; selectable days.
- **Morning window** (optional): starts at a fixed time; ends at sunrise ± minutes, at a fixed time, or when light rises above a threshold; selectable days.
- **Weighted lights**: a 0–5 weight per light sets how often and how long it is switched on.
- **Per-light illuminance sensor** (optional): if the room is already lit, skip it and pick another light, switch it on anyway, or run an action (script, scene, automation) instead; optional early switch-off when the room becomes lit.
- **Optional actions** when the simulator switches a light on or off.
- **Gradual end of evening**: each light goes off 1 to 5 minutes before the drawn end time, never all at once.
- **Coming home at night**: the simulator's lights go off, except those marked "keep on" when it is dark.
- **Light check**: a light that does not confirm it switched on is set aside for a configurable time.
- **Resume after a Home Assistant restart**: each light keeps its switch-off time.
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

The setup flow asks what triggers Auto mode (alarm, people or either) and which lights to use. If it finds a hand-made simulator built from `simulateur_presence_*` helpers, it offers to import its settings (time windows, days, rhythm, weights, mode) without changing them. These helper names are French because the original project defined them.

Everything else is set in the **Lights Simulator** sidebar panel. Every Home Assistant user can change the settings, not only administrators.

| Tab | Content |
|---|---|
| Status | Status, mode, planned or actual start, drawn end time, sunrise and sunset, lit lights with switch-off time, sidebar display, log |
| Time windows | Evening and morning windows: Sun / Fixed time / Brightness, end and variation, days |
| Lights | One row per light; light form: weight, light sensor, threshold, behavior if the room is lit, actions, coming home at night; Test button |
| Rhythm | Trigger (alarm, people), on times, pauses, simultaneous lights, light check |
| Entities | The created entities with their state |
| Backup | Create, restore, download or delete a backup; download or import a file |

## Screenshots

| | |
|---|---|
| **Status**<br>![Status](docs/screenshots/status.png) | **Time windows**<br>![Time windows](docs/screenshots/time-windows.png) |
| **Lights**<br>![Lights](docs/screenshots/lights.png) | **Light form**<br>![Light form](docs/screenshots/light-form.png) |
| **Rhythm**<br>![Rhythm](docs/screenshots/rhythm.png) | **Backup**<br>![Backup](docs/screenshots/backup.png) |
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
| `number.lights_simulator_<light>_weight` | Weight of the light (0 to 5) |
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
