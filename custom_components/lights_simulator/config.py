"""Reading of the stored settings: defaults, profiles and conversion of the former weights."""

from __future__ import annotations

import copy
from typing import Any

from .const import (
    PROFILE_EXAMPLE_IDS,
    default_light,
    default_profile,
    default_settings,
    example_profiles,
)

OLD_RHYTHM = {"on_min": 10, "on_max": 60, "pause_min": 5, "pause_max": 20}
OLD_WEIGHT_NAMES = {1: "Rare", 2: "Occasional", 3: "Normal", 4: "Frequent", 5: "Very frequent"}


def merge(default: Any, value: Any) -> Any:
    """Complete settings with the default values (recursive on dicts)."""
    if isinstance(default, dict) and isinstance(value, dict):
        res = copy.deepcopy(default)
        for key, val in value.items():
            res[key] = merge(default.get(key), val) if key in default else copy.deepcopy(val)
        return res
    if value is None:
        return copy.deepcopy(default)
    return copy.deepcopy(value)


def _convert_weights(settings: dict) -> None:
    """Up to version 2026.12.1, lights had a weight and shared one rhythm: turn both into profiles.

    One pause was shared by all lights, so a light's own pause grows with its share of the weights.
    """
    rhythm = {**OLD_RHYTHM, **{k: int(v) for k, v in settings["rhythm"].items() if k in OLD_RHYTHM}}
    low, high = sorted((rhythm["on_min"], rhythm["on_max"]))
    middle = (low + high) // 2
    weights = {}
    for light in settings["lights"]:
        weight = min(5, max(0, int(light.pop("weight", 3) or 0)))
        if weight == 0:
            light["enabled"] = False
            weight = 3
        elif light.get("enabled", True):
            weights[light.get("id")] = weight
        light["profile"] = weight
    total = sum(weights.values())
    profiles = []
    for weight in sorted({light["profile"] for light in settings["lights"]}):
        share = max(1.0, total / weight)
        profiles.append({
            **default_profile(weight, OLD_WEIGHT_NAMES[weight]),
            "on_min": max(1, middle if weight >= 4 else low),
            "on_max": max(1, middle if weight <= 2 else high),
            "pause_min": min(1440, max(1, round(rhythm["pause_min"] * share))),
            "pause_max": min(1440, max(1, round(rhythm["pause_max"] * share))),
        })
    if profiles:
        settings["profiles"] = profiles + example_profiles(PROFILE_EXAMPLE_IDS)


def normalize_settings(raw: dict) -> dict:
    """Full settings: defaults filled in, former weights converted, every light with an existing profile."""
    settings = merge(default_settings(), dict(raw))
    settings["lights"] = [l for l in settings.get("lights") or [] if isinstance(l, dict)]
    if not raw.get("profiles"):
        _convert_weights(settings)
    for key in OLD_RHYTHM:
        settings["rhythm"].pop(key, None)
    settings["profiles"] = sorted(
        (merge(default_profile(p["id"], p.get("name") or f"Profile {p['id']}"), p) for p in settings["profiles"]),
        key=lambda p: p["id"],
    )
    ids = [p["id"] for p in settings["profiles"]]
    lights = []
    for light in settings["lights"]:
        light.pop("weight", None)
        light = merge(
            default_light(light.get("id", ""), light.get("entity_id", ""), light.get("name") or light.get("entity_id", "")),
            light,
        )
        if light["profile"] not in ids:
            light["profile"] = ids[0]
        lights.append(light)
    settings["lights"] = lights
    return settings
