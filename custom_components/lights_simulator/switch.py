"""One switch per light: used by the simulator or not."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import SimulatorLightEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add_entities: AddEntitiesCallback) -> None:
    engine = hass.data[DOMAIN][entry.entry_id]
    add_entities([LightEnabled(engine, l) for l in engine.settings["lights"]])


class LightEnabled(SimulatorLightEntity, SwitchEntity):
    """Is the light part of the simulation?"""

    _attr_icon = "mdi:lightbulb-auto"

    def __init__(self, engine, light: dict) -> None:
        super().__init__(engine, light, "enabled", light["name"])

    @property
    def is_on(self) -> bool:
        return bool((self.light or {}).get("enabled"))

    @property
    def extra_state_attributes(self) -> dict:
        return {"light": (self.light or {}).get("entity_id")}

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.update_light(enabled=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.update_light(enabled=False)
