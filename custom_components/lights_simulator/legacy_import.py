"""Import the settings of a hand-made simulator built from the original French helpers."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.util import slugify

from .const import BOUNDARY_FIXED, BOUNDARY_SUN, MODE_OFF, MODE_AUTO, MODE_FORCED, default_light

# The names below are the entity IDs and option texts of the original French helpers.
# They must stay as they are, otherwise the import no longer finds them.
PREFIX = "simulateur_presence"
LEGACY_DAYS = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"]


def legacy_settings_present(hass: HomeAssistant) -> bool:
    """Do the helpers of a hand-made simulator exist?"""
    return hass.states.get(f"input_select.{PREFIX}_mode") is not None


def _state(hass: HomeAssistant, entity_id: str) -> str | None:
    state = hass.states.get(entity_id)
    return None if state is None or state.state in ("unknown", "unavailable") else state.state


def _number(hass: HomeAssistant, entity_id: str, default: int) -> int:
    try:
        return int(float(_state(hass, entity_id) or default))
    except ValueError:
        return default


def _time_value(hass: HomeAssistant, entity_id: str, default: str) -> str:
    value = _state(hass, entity_id)
    return value[:5] if value and len(value) >= 5 else default


def _days(hass: HomeAssistant, prefix: str, default: list[int]) -> list[int]:
    states = [_state(hass, f"input_boolean.{PREFIX}_{prefix}_{j}") for j in LEGACY_DAYS]
    if all(e is None for e in states):
        return default
    return [i for i, e in enumerate(states) if e == "on"]


def legacy_mode(hass: HomeAssistant) -> str:
    """Mode of the old simulator."""
    value = _state(hass, f"input_select.{PREFIX}_mode") or ""
    if value.startswith("Arr"):
        return MODE_OFF
    if value.startswith("Forc"):
        return MODE_FORCED
    return MODE_AUTO


def import_settings(hass: HomeAssistant, settings: dict) -> dict:
    """Complete settings with those of the old simulator (windows, days, rhythm, lights)."""
    p = PREFIX
    evening = settings["evening"]
    night = _state(hass, f"input_boolean.{p}_attendre_nuit") != "off"
    evening["start_mode"] = BOUNDARY_SUN if night else BOUNDARY_FIXED
    evening["sunset_offset"] = _number(hass, f"input_number.{p}_decalage_coucher", evening["sunset_offset"])
    evening["start_time"] = _time_value(hass, f"input_datetime.{p}_debut", evening["start_time"])
    evening["end"] = _time_value(hass, f"input_datetime.{p}_fin", evening["end"])
    evening["variation"] = _number(hass, f"input_number.{p}_variation_fin", evening["variation"])
    evening["days"] = _days(hass, "soir", evening["days"])

    morning = settings["morning"]
    morning["active"] = _state(hass, f"input_boolean.{p}_matin") == "on"
    morning["start"] = _time_value(hass, f"input_datetime.{p}_matin_debut", morning["start"])
    morning["end_mode"] = BOUNDARY_FIXED if _state(hass, f"input_select.{p}_matin_fin_mode") == "Heure fixe" else BOUNDARY_SUN
    morning["sunrise_offset"] = _number(hass, f"input_number.{p}_decalage_lever", morning["sunrise_offset"])
    morning["end_time"] = _time_value(hass, f"input_datetime.{p}_matin_fin", morning["end_time"])
    morning["days"] = _days(hass, "matin", morning["days"])

    rhythm = settings["rhythm"]
    for key, entity in (
        ("on_min", "allumage_min"), ("on_max", "allumage_max"),
        ("pause_min", "pause_min"), ("pause_max", "pause_max"), ("max_simultaneous", "simultanees"),
    ):
        rhythm[key] = _number(hass, f"input_number.{p}_{entity}", rhythm[key])

    # Lights: each "sim_presence_poids_<x>" weight goes to the light whose entity contains <x>.
    suffixes = [
        e.entity_id.removeprefix("input_number.sim_presence_poids_")
        for e in hass.states.async_all("input_number")
        if e.entity_id.startswith("input_number.sim_presence_poids_")
    ]
    for light in settings["lights"]:
        object_id = light["entity_id"].split(".", 1)[1]
        suffix = next((s for s in sorted(suffixes, key=len, reverse=True) if s in object_id), None)
        if not suffix:
            continue
        light["weight"] = _number(hass, f"input_number.sim_presence_poids_{suffix}", light["weight"])
        checkbox = hass.states.get(f"input_boolean.sim_presence_{suffix}")
        if checkbox is not None:
            light["enabled"] = checkbox.state == "on"
            name = str(checkbox.attributes.get("friendly_name", "")).removeprefix("Sim présence").strip()
            if name:
                light["name"] = name[0].upper() + name[1:]
    return settings


def lights_from_entities(hass: HomeAssistant, entities: list[str]) -> list[dict]:
    """Create the list of lights from the selected light entities."""
    lights, ids = [], set()
    for entity_id in entities:
        state = hass.states.get(entity_id)
        name = str(state.attributes.get("friendly_name")) if state else entity_id.split(".", 1)[1]
        base = slugify(name) or slugify(entity_id.split(".", 1)[1])
        light_id, n = base, 2
        while light_id in ids:
            light_id, n = f"{base}_{n}", n + 1
        ids.add(light_id)
        lights.append(default_light(light_id, entity_id, name))
    return lights
