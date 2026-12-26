"""Constants of Lights Simulator."""

from __future__ import annotations

DOMAIN = "lights_simulator"
VERSION = "2026.12.1"
DEVICE_NAME = "Lights Simulator"

PANEL_URL = "lights-simulator"
PANEL_TITLE = "Lights Simulator"
PANEL_ICON = "mdi:home-lightbulb"
PANEL_ELEMENT = "lights-simulator-panel"
CARD_ELEMENT = "lights-simulator-card"
STATIC_URL = "/lights_simulator_static"

BACKUPS_MAX = 10
BACKUP_FORMAT = 1

SIGNAL_UPDATE = f"{DOMAIN}_update_{{}}"

PLATFORMS = ["binary_sensor", "number", "select", "sensor", "switch"]

MODE_OFF = "off"
MODE_AUTO = "auto"
MODE_FORCED = "forced"
MODES = [MODE_OFF, MODE_AUTO, MODE_FORCED]
MODE_LABELS = {MODE_OFF: "Off", MODE_AUTO: "Auto", MODE_FORCED: "Forced"}

BOUNDARY_SUN = "sun"
BOUNDARY_FIXED = "fixed"
BOUNDARY_LUX = "lux"
BOUNDARIES = [BOUNDARY_SUN, BOUNDARY_FIXED, BOUNDARY_LUX]

TRIGGER_ALARM = "alarm"
TRIGGER_PEOPLE = "people"
TRIGGER_EITHER = "either"
TRIGGERS = [TRIGGER_ALARM, TRIGGER_PEOPLE, TRIGGER_EITHER]

IF_LIT_OTHER = "other"
IF_LIT_ANYWAY = "anyway"
IF_LIT_ACTION = "action"
IF_LIT = [IF_LIT_OTHER, IF_LIT_ANYWAY, IF_LIT_ACTION]

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

LOG_MAX = 30


def default_settings() -> dict:
    """Settings of a new installation."""
    return {
        "trigger": TRIGGER_ALARM,
        "alarm": None,
        "away_states": ["armed_away"],
        "people": [],
        "empty_delay": 5,
        "show_in_sidebar": True,
        "evening": {
            "start_mode": BOUNDARY_SUN,
            "sunset_offset": 7,
            "start_time": "17:30",
            "lux_sensor": None,
            "lux_threshold": 30,
            "lux_duration": 5,
            "lux_not_before": "16:00",
            "end": "23:30",
            "variation": 30,
            "days": [0, 1, 2, 3, 4, 5, 6],
        },
        "morning": {
            "active": False,
            "start": "06:45",
            "variation": 0,
            "end_mode": BOUNDARY_SUN,
            "sunrise_offset": 0,
            "end_time": "07:45",
            "lux_sensor": None,
            "lux_threshold": 30,
            "lux_latest": "08:30",
            "days": [0, 1, 2, 3, 4],
        },
        "rhythm": {
            "on_min": 10,
            "on_max": 60,
            "pause_min": 5,
            "pause_max": 20,
            "max_simultaneous": 2,
            "confirmation_s": 15,
            "cooldown_min": 30,
        },
        "lights": [],
    }


def default_light(light_id: str, entity_id: str, name: str) -> dict:
    """Settings of a new light."""
    return {
        "id": light_id,
        "entity_id": entity_id,
        "name": name,
        "enabled": True,
        "weight": 3,
        "sensor": None,
        "threshold": 50,
        "if_lit": IF_LIT_OTHER,
        "lit_action": None,
        "turn_off_if_lit": False,
        "on_action": None,
        "off_action": None,
        "keep_on_return": False,
    }
