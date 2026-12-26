"""Websocket commands used by the panel and the card."""

from __future__ import annotations

import copy
import re
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util, slugify

from .const import (
    ALARM_DOMAINS,
    BOUNDARIES,
    DOMAIN,
    HISTORY_HOURS,
    IF_LIT,
    MODES,
    PERIODS,
    PROFILES_MAX,
    REFS,
    TRIGGERS,
    default_light,
    default_profile,
    default_settings,
)
from .engine import Engine

SIMPLE_SECTIONS = {"evening", "morning", "rhythm"}
GENERAL_KEYS = {"trigger", "alarm", "away_states", "switch_away", "people", "empty_delay", "show_in_sidebar"}
LIGHT_RELOAD_KEYS = ("entity_id", "name", "sensor")
CLEARABLE = {"alarm", "lux_sensor"}  # settings that can be cleared (None)
MINIMUMS = {
    "min_simultaneous": 0, "max_simultaneous": 1,
    "confirmation_s": 1, "cooldown_min": 0, "empty_delay": 0, "lux_duration": 0, "variation": 0,
    "lux_threshold": 0,
}


def _clean_values(section: str, values: dict) -> dict:
    """Check and convert the values sent by the panel, based on the default settings.

    A cleared number or time field (None) is ignored: the old value is kept.
    """
    defaults = default_settings()
    template = {k: defaults[k] for k in GENERAL_KEYS} if section == "general" else defaults[section]
    clean: dict = {}
    for key, val in values.items():
        if key not in template:
            raise vol.Invalid(f"Unknown setting: {key}")
        default = template[key]
        if val is None:
            if key in CLEARABLE:
                clean[key] = None
            continue
        if key == "trigger" and val not in TRIGGERS:
            raise vol.Invalid("Invalid trigger")
        if key == "alarm" and str(val).split(".", 1)[0] not in ALARM_DOMAINS:
            raise vol.Invalid("The entity must be an alarm, a helper (input_boolean), a switch or a binary sensor")
        if key == "switch_away" and val not in ("on", "off"):
            raise vol.Invalid("Invalid switch_away")
        if key in ("start_mode", "end_mode") and val not in BOUNDARIES:
            raise vol.Invalid(f"Invalid {key}")
        if isinstance(default, bool):
            clean[key] = bool(val)
        elif isinstance(default, int):
            clean[key] = max(MINIMUMS.get(key, -10_000), int(vol.Coerce(float)(val)))
        elif isinstance(default, float):
            clean[key] = vol.Coerce(float)(val)
        elif isinstance(default, list):
            if not isinstance(val, list):
                raise vol.Invalid(f"{key} must be a list")
            clean[key] = sorted({int(v) for v in val if 0 <= int(v) <= 6}) if key == "days" else [str(v) for v in val]
        else:
            clean[key] = str(val)
    return clean


def _engine(hass: HomeAssistant) -> Engine | None:
    engines = hass.data.get(DOMAIN) or {}
    return next(iter(engines.values()), None)


def _no_engine(connection, msg) -> None:
    connection.send_error(msg["id"], "not_configured", "Lights Simulator is not set up")


def _backup_summary(engine: Engine) -> list[dict]:
    return [
        {"id": s["id"], "name": s["name"], "date": s["date"], "version": s.get("version"),
         "lights": len(s["settings"].get("lights", []))}
        for s in engine.backups
    ]


def _full_state(hass: HomeAssistant, engine: Engine) -> dict:
    registry = er.async_get(hass)
    entities = []
    for reg_entry in er.async_entries_for_config_entry(registry, engine.entry.entry_id):
        state = hass.states.get(reg_entry.entity_id)
        entities.append({
            "entity_id": reg_entry.entity_id,
            "name": reg_entry.name or reg_entry.original_name,
            "state": state.state if state else None,
        })
    return {
        "settings": engine.settings,
        "snapshot": engine.snapshot(),
        "backups": _backup_summary(engine),
        "entities": sorted(entities, key=lambda e: e["entity_id"]),
    }


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register the commands (once per start)."""
    for command in (
        ws_state, ws_runs, ws_mode, ws_settings, ws_light_save, ws_light_delete, ws_light_test,
        ws_profile_save, ws_profile_delete, ws_profile_preview,
        ws_backup_create, ws_backup_delete, ws_backup_restore, ws_export, ws_import,
    ):
        websocket_api.async_register_command(hass, command)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/state"})
@callback
def ws_state(hass: HomeAssistant, connection, msg: dict) -> None:
    """Settings, current state, backups and entities."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    connection.send_result(msg["id"], _full_state(hass, engine))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/runs"})
@callback
def ws_runs(hass: HomeAssistant, connection, msg: dict) -> None:
    """When the simulator had which light on, as [on, off or None] timestamps (History tab)."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    connection.send_result(msg["id"], {"now": dt_util.utcnow().timestamp(), "hours": HISTORY_HOURS, "runs": engine.runs})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/mode", vol.Required("mode"): vol.In(MODES)})
@websocket_api.async_response
async def ws_mode(hass: HomeAssistant, connection, msg: dict) -> None:
    """Change the mode (available to all users, like the selector)."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    await engine.async_change_mode(msg["mode"])
    connection.send_result(msg["id"], _full_state(hass, engine))


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/settings",
    vol.Required("section"): vol.In(sorted(SIMPLE_SECTIONS | {"general"})),
    vol.Required("values"): dict,
})
@websocket_api.async_response
async def ws_settings(hass: HomeAssistant, connection, msg: dict) -> None:
    """Change part of the settings (general, evening, morning, rhythm)."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    settings = engine.settings
    try:
        values = _clean_values(msg["section"], msg["values"])
    except (vol.Invalid, ValueError, TypeError) as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    own = er.async_get(hass).async_get(values.get("alarm") or "")
    if own is not None and own.platform == DOMAIN:
        connection.send_error(msg["id"], "invalid", "Lights Simulator cannot be triggered by its own entities")
        return
    if msg["section"] == "general":
        settings.update(values)
    else:
        settings[msg["section"]].update(values)
    if settings["rhythm"]["min_simultaneous"] > settings["rhythm"]["max_simultaneous"]:
        connection.send_error(msg["id"], "invalid", "The minimum number of lights cannot be higher than the maximum")
        return
    await engine.async_update_settings(settings)
    connection.send_result(msg["id"], _full_state(hass, engine))


_MINUTES = vol.All(vol.Coerce(int), vol.Range(min=1, max=1440))
_OFFSET = vol.All(vol.Coerce(int), vol.Range(min=-720, max=720))


def _name(value: Any) -> str:
    name = str(value).strip()
    if not 1 <= len(name) <= 40:
        raise vol.Invalid("the name must have 1 to 40 characters")
    return name


def _clock(value: Any) -> str:
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(value)[:5]):
        raise vol.Invalid("invalid time")
    return str(value)[:5]


def _period_schema(defaults: dict) -> vol.Schema:
    return vol.Schema({
        vol.Optional("mode", default=defaults["mode"]): vol.In(PERIODS),
        **{vol.Optional(f"{side}_ref", default=defaults[f"{side}_ref"]): vol.In(REFS) for side in ("from", "to")},
        **{vol.Optional(f"{side}_offset", default=0): _OFFSET for side in ("from", "to")},
        **{vol.Optional(f"{side}_time", default=defaults[f"{side}_time"]): _clock for side in ("from", "to")},
    }, extra=vol.REMOVE_EXTRA)


_PROFILE_DEFAULTS = default_profile(0, "")
PROFILE_SCHEMA = vol.Schema({
    vol.Optional("id"): vol.All(int, vol.Range(min=0, max=PROFILES_MAX - 1)),
    vol.Required("name"): _name,
    **{vol.Optional(k, default=_PROFILE_DEFAULTS[k]): _MINUTES for k in ("on_min", "on_max", "pause_min", "pause_max")},
    vol.Optional("counts", default=True): bool,
    **{vol.Optional(k, default=dict): _period_schema(_PROFILE_DEFAULTS[k]) for k in ("evening", "morning")},
}, extra=vol.REMOVE_EXTRA)


def _checked_profile(data: dict) -> dict:
    """Check a profile; minimum and maximum in the wrong order are swapped."""
    profile = PROFILE_SCHEMA({k: v for k, v in data.items() if v is not None})
    for what in ("on", "pause"):
        profile[f"{what}_min"], profile[f"{what}_max"] = sorted((profile[f"{what}_min"], profile[f"{what}_max"]))
    return profile


LIGHT_SCHEMA = vol.Schema({
    vol.Optional("id"): str,
    vol.Required("entity_id"): str,
    vol.Required("name"): str,
    vol.Optional("enabled", default=True): bool,
    vol.Optional("profile"): vol.All(int, vol.Range(min=0, max=PROFILES_MAX - 1)),
    vol.Optional("random_brightness", default=False): bool,
    **{
        vol.Optional(k, default=default_light("", "", "")[k]): vol.All(vol.Coerce(int), vol.Range(min=1, max=100))
        for k in ("brightness_min", "brightness_max")
    },
    vol.Optional("sensor"): vol.Any(None, str),
    vol.Optional("threshold", default=50): vol.Coerce(float),
    vol.Optional("if_lit", default="other"): vol.In(IF_LIT),
    vol.Optional("lit_action"): vol.Any(None, str),
    vol.Optional("turn_off_if_lit", default=False): bool,
    vol.Optional("on_action"): vol.Any(None, str),
    vol.Optional("off_action"): vol.Any(None, str),
    vol.Optional("keep_on_return", default=False): bool,
}, extra=vol.REMOVE_EXTRA)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/light_save", vol.Required("light"): dict})
@websocket_api.async_response
async def ws_light_save(hass: HomeAssistant, connection, msg: dict) -> None:
    """Add or change a light."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    try:
        light = LIGHT_SCHEMA({k: v for k, v in msg["light"].items() if v is not None or k in ("sensor", "lit_action", "on_action", "off_action")})
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    light["brightness_min"], light["brightness_max"] = sorted((light["brightness_min"], light["brightness_max"]))
    if not light["entity_id"].startswith("light."):
        connection.send_error(msg["id"], "invalid", "The entity must be a light (light.*)")
        return
    settings = engine.settings
    if "profile" in light and light["profile"] not in {p["id"] for p in settings["profiles"]}:
        connection.send_error(msg["id"], "not_found", "Profile not found")
        return
    lights = settings["lights"]
    existing = next((l for l in lights if l["id"] == light.get("id")), None)
    if any(l["entity_id"] == light["entity_id"] and l is not existing for l in lights):
        connection.send_error(msg["id"], "duplicate", "This light is already in the list")
        return
    if existing is None:
        base = slugify(light["name"]) or "light"
        ids, light_id, n = {l["id"] for l in lights}, base, 2
        while light_id in ids:
            light_id, n = f"{base}_{n}", n + 1
        new_light = default_light(light_id, light["entity_id"], light["name"])
        new_light["profile"] = settings["profiles"][0]["id"]
        new_light.update({k: v for k, v in light.items() if k != "id"})
        lights.append(new_light)
        reload = True
    else:
        reload = any(existing.get(k) != light.get(k) for k in LIGHT_RELOAD_KEYS)
        existing.update({k: v for k, v in light.items() if k != "id"})
    await engine.async_update_settings(settings, reload=reload)
    connection.send_result(msg["id"], {"reloaded": reload})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/light_delete", vol.Required("light_id"): str})
@websocket_api.async_response
async def ws_light_delete(hass: HomeAssistant, connection, msg: dict) -> None:
    """Remove a light (and its entities)."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    settings = engine.settings
    light_id = msg["light_id"]
    light = next((l for l in settings["lights"] if l["id"] == light_id), None)
    if light is None:
        connection.send_error(msg["id"], "not_found", "Light not found")
        return
    settings["lights"] = [l for l in settings["lights"] if l["id"] != light_id]
    registry = er.async_get(hass)
    prefix = f"{engine.entry.entry_id}_light_"
    for reg_entry in er.async_entries_for_config_entry(registry, engine.entry.entry_id):
        if reg_entry.unique_id.startswith(prefix) and reg_entry.unique_id[len(prefix):].rsplit("_", 1)[0] == light_id:
            registry.async_remove(reg_entry.entity_id)
    await engine.async_update_settings(settings, reload=True)
    connection.send_result(msg["id"], {"reloaded": True})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/light_test", vol.Required("light_id"): str})
@websocket_api.async_response
async def ws_light_test(hass: HomeAssistant, connection, msg: dict) -> None:
    """Turn the light on for 2 minutes to check that it responds."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    await engine.async_test_light(msg["light_id"])
    connection.send_result(msg["id"], _full_state(hass, engine))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/profile_save", vol.Required("profile"): dict})
@websocket_api.async_response
async def ws_profile_save(hass: HomeAssistant, connection, msg: dict) -> None:
    """Add or change a profile."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    try:
        profile = _checked_profile(msg["profile"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid", f"Invalid profile: {err}")
        return
    settings = engine.settings
    others = [p for p in settings["profiles"] if p["id"] != profile.get("id")]
    if any(p["name"].casefold() == profile["name"].casefold() for p in others):
        connection.send_error(msg["id"], "duplicate", "Another profile already has this name")
        return
    if "id" not in profile:
        free = [i for i in range(PROFILES_MAX) if i not in {p["id"] for p in others}]
        if not free:
            connection.send_error(msg["id"], "full", f"No more than {PROFILES_MAX} profiles are possible")
            return
        profile["id"] = free[0]
    settings["profiles"] = sorted([*others, profile], key=lambda p: p["id"])
    await engine.async_update_settings(settings)
    connection.send_result(msg["id"], _full_state(hass, engine))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/profile_delete", vol.Required("profile_id"): int})
@websocket_api.async_response
async def ws_profile_delete(hass: HomeAssistant, connection, msg: dict) -> None:
    """Delete a profile that no light uses."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    settings = engine.settings
    profile_id = msg["profile_id"]
    if profile_id not in {p["id"] for p in settings["profiles"]}:
        connection.send_error(msg["id"], "not_found", "Profile not found")
        return
    users = [l["name"] for l in settings["lights"] if l["profile"] == profile_id]
    if users:
        connection.send_error(msg["id"], "in_use", f"This profile is used by: {', '.join(users)}")
        return
    if len(settings["profiles"]) == 1:
        connection.send_error(msg["id"], "in_use", "At least one profile is needed")
        return
    settings["profiles"] = [p for p in settings["profiles"] if p["id"] != profile_id]
    await engine.async_update_settings(settings)
    connection.send_result(msg["id"], _full_state(hass, engine))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/profile_preview", vol.Required("profile"): dict})
@callback
def ws_profile_preview(hass: HomeAssistant, connection, msg: dict) -> None:
    """Periods that a profile would have, without saving it."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    try:
        profile = _checked_profile({**msg["profile"], "name": msg["profile"].get("name") or "-"})
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid", f"Invalid profile: {err}")
        return
    connection.send_result(msg["id"], engine.profile_preview(profile))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/backup_create", vol.Optional("name"): str})
@websocket_api.async_response
async def ws_backup_create(hass: HomeAssistant, connection, msg: dict) -> None:
    """Keep a copy of the configuration in Home Assistant."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    await engine.async_create_backup(msg.get("name"))
    connection.send_result(msg["id"], _full_state(hass, engine))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/backup_delete", vol.Required("backup_id"): str})
@websocket_api.async_response
async def ws_backup_delete(hass: HomeAssistant, connection, msg: dict) -> None:
    """Delete a backup."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    await engine.async_delete_backup(msg["backup_id"])
    connection.send_result(msg["id"], _full_state(hass, engine))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/backup_restore", vol.Required("backup_id"): str})
@websocket_api.async_response
async def ws_backup_restore(hass: HomeAssistant, connection, msg: dict) -> None:
    """Restore a backup (the current configuration is copied first)."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    backup = next((s for s in engine.backups if s["id"] == msg["backup_id"]), None)
    if backup is None:
        connection.send_error(msg["id"], "not_found", "Backup not found")
        return
    await engine.async_restore(copy.deepcopy(backup["settings"]), f"restore of “{backup['name']}”")
    connection.send_result(msg["id"], {"reloaded": True})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/export", vol.Optional("backup_id"): str})
@callback
def ws_export(hass: HomeAssistant, connection, msg: dict) -> None:
    """Current configuration (or that of a backup) in file format."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    data = engine.export()
    if msg.get("backup_id"):
        backup = next((s for s in engine.backups if s["id"] == msg["backup_id"]), None)
        if backup is None:
            connection.send_error(msg["id"], "not_found", "Backup not found")
            return
        data.update(date=backup["date"], name=backup["name"], settings=backup["settings"])
    connection.send_result(msg["id"], data)


def validate_file(data: Any) -> dict:
    """Check an imported configuration file; return its settings."""
    if not isinstance(data, dict) or data.get("integration") != DOMAIN:
        raise vol.Invalid("This file is not a Lights Simulator configuration")
    settings = data.get("settings")
    if not isinstance(settings, dict) or not isinstance(settings.get("lights", []), list):
        raise vol.Invalid("Incomplete file: settings missing")
    ids = set()
    for light in settings.get("lights", []):
        if not isinstance(light, dict) or not str(light.get("entity_id", "")).startswith("light."):
            raise vol.Invalid("Invalid file: a light has no light entity")
        if not light.get("id") or light["id"] in ids:
            raise vol.Invalid("Invalid file: missing or duplicate light IDs")
        ids.add(light["id"])
    if settings.get("profiles"):
        if not isinstance(settings["profiles"], list) or not all(isinstance(p, dict) for p in settings["profiles"]):
            raise vol.Invalid("Invalid file: invalid profiles")
        profiles = [_checked_profile(p) for p in settings["profiles"]]
        for unique in ({p.get("id") for p in profiles}, {p["name"].casefold() for p in profiles}):
            if len(unique) != len(profiles) or None in unique:
                raise vol.Invalid("Invalid file: missing or duplicate profile IDs or names")
        settings = {**settings, "profiles": profiles}
    return settings


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/import", vol.Required("data"): dict})
@websocket_api.async_response
async def ws_import(hass: HomeAssistant, connection, msg: dict) -> None:
    """Replace the configuration with that of a file (safety copy made first)."""
    engine = _engine(hass)
    if engine is None:
        _no_engine(connection, msg)
        return
    try:
        settings = validate_file(msg["data"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    await engine.async_restore(settings, "file import")
    connection.send_result(msg["id"], {"reloaded": True})
