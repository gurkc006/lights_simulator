"""Constants of Lights Simulator."""

from __future__ import annotations

DOMAIN = "lights_simulator"
VERSION = "2026.12.6"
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

PLATFORMS = ["binary_sensor", "select", "sensor", "switch"]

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
# Entities that can trigger Auto mode in place of an alarm: they are simply on or off
SWITCH_DOMAINS = ["input_boolean", "switch", "binary_sensor"]
ALARM_DOMAINS = ["alarm_control_panel", *SWITCH_DOMAINS]
# Someone is entering or the alarm went off: this says nothing about who is home
ALARM_UNDECIDED = ["pending", "triggered"]
TRIGGERS = [TRIGGER_ALARM, TRIGGER_PEOPLE, TRIGGER_EITHER]

IF_LIT_OTHER = "other"
IF_LIT_ANYWAY = "anyway"
IF_LIT_ACTION = "action"
IF_LIT = [IF_LIT_OTHER, IF_LIT_ANYWAY, IF_LIT_ACTION]

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

LOG_MAX = 30
HISTORY_HOURS = 24

PERIOD_FULL = "full"
PERIOD_CUSTOM = "custom"
PERIOD_OFF = "off"
PERIODS = [PERIOD_FULL, PERIOD_CUSTOM, PERIOD_OFF]

REF_START = "start"
REF_END = "end"
REF_TIME = "time"
REFS = [REF_START, REF_END, REF_TIME]

PROFILES_MAX = 10
PROFILE_EXAMPLE_IDS = (6, 7, 8)


def default_period(mode: str = PERIOD_FULL, **values) -> dict:
    """When a profile applies within the evening or morning window."""
    return {
        "mode": mode,
        "from_ref": REF_START, "from_offset": 0, "from_time": "18:00",
        "to_ref": REF_END, "to_offset": 0, "to_time": "22:00",
        **values,
    }


def default_profile(profile_id: int, name: str) -> dict:
    """Settings of a new profile."""
    return {
        "id": profile_id,
        "name": name,
        "on_min": 20,
        "on_max": 60,
        "pause_min": 15,
        "pause_max": 45,
        "counts": True,
        "evening": default_period(),
        "morning": default_period(from_time="06:00", to_time="07:00"),
    }


def example_profiles(ids: tuple[int, int, int]) -> list[dict]:
    """Ready-made profiles: hallway, almost always on, bedside lamp."""
    hallway, always, bedside = ids
    return [
        {**default_profile(hallway, "Hallway"), "on_min": 2, "on_max": 5, "pause_min": 45, "pause_max": 120},
        {**default_profile(always, "Almost always on"), "on_min": 90, "on_max": 180, "pause_min": 3, "pause_max": 10,
         "counts": False},
        {**default_profile(bedside, "Bedside lamp"), "on_min": 25, "on_max": 35, "pause_min": 240, "pause_max": 240,
         "counts": False,
         "evening": default_period(PERIOD_CUSTOM, from_ref=REF_END, from_offset=-25, to_offset=10),
         "morning": default_period(PERIOD_OFF, from_time="06:00", to_time="07:00")},
    ]


def default_settings() -> dict:
    """Settings of a new installation."""
    return {
        "trigger": TRIGGER_ALARM,
        "alarm": None,
        "away_states": ["armed_away"],
        "switch_away": "on",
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
            "min_simultaneous": 0,
            "max_simultaneous": 2,
            "take_over": False,
            "confirmation_s": 15,
            "cooldown_min": 30,
        },
        "profiles": [default_profile(0, "Normal"), *example_profiles((1, 2, 3))],
        "lights": [],
    }


def default_light(light_id: str, entity_id: str, name: str) -> dict:
    """Settings of a new light."""
    return {
        "id": light_id,
        "entity_id": entity_id,
        "name": name,
        "enabled": True,
        "profile": 0,
        "random_brightness": False,
        "brightness_min": 40,
        "brightness_max": 80,
        "sensor": None,
        "threshold": 50,
        "if_lit": IF_LIT_OTHER,
        "lit_action": None,
        "turn_off_if_lit": False,
        "on_action": None,
        "off_action": None,
        "keep_on_return": False,
    }
