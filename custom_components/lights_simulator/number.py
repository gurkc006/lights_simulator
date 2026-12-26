"""One weight per light (0 = never, 5 = often and for long)."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import SimulatorLightEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add_entities: AddEntitiesCallback) -> None:
    engine = hass.data[DOMAIN][entry.entry_id]
    add_entities([LightWeight(engine, l) for l in engine.settings["lights"]])


class LightWeight(SimulatorLightEntity, NumberEntity):
    """Relative frequency and duration of the light."""

    _attr_icon = "mdi:scale-balance"
    _attr_native_min_value = 0
    _attr_native_max_value = 5
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(self, engine, light: dict) -> None:
        super().__init__(engine, light, "weight", f"{light['name']} weight")

    @property
    def native_value(self) -> float:
        return float((self.light or {}).get("weight", 0))

    async def async_set_native_value(self, value: float) -> None:
        await self.update_light(weight=int(value))
