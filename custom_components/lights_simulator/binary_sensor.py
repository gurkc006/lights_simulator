"""Binary sensors: simulation running, house empty, time window, room lit."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import SimulatorLightEntity, SimulatorEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add_entities: AddEntitiesCallback) -> None:
    engine = hass.data[DOMAIN][entry.entry_id]
    entities: list = [
        Indicator(engine, "active", "Running", "mdi:home-lightbulb", lambda m: m.active),
        Indicator(engine, "house_empty", "House empty", "mdi:home-export-outline", lambda m: m.empty),
        Indicator(engine, "in_window", "Time window", "mdi:clock-time-eight-outline", lambda m: m.in_window),
    ]
    entities += [RoomLit(engine, l) for l in engine.settings["lights"] if l.get("sensor")]
    add_entities(entities)


class Indicator(SimulatorEntity, BinarySensorEntity):
    """General state of the simulator."""

    def __init__(self, engine, key, name, icon, reader) -> None:
        super().__init__(engine, key, name)
        self._attr_icon = icon
        self._reader = reader

    @property
    def is_on(self) -> bool:
        return bool(self._reader(self.engine))


class RoomLit(SimulatorLightEntity, BinarySensorEntity):
    """Is the light's room already lit (based on its sensor and threshold)?"""

    _attr_device_class = BinarySensorDeviceClass.LIGHT

    def __init__(self, engine, light: dict) -> None:
        super().__init__(engine, light, "lit", f"{light['name']} room lit")

    @property
    def available(self) -> bool:
        light = self.light
        return bool(light and self.engine._lux_value(light.get("sensor")) is not None)

    @property
    def is_on(self) -> bool | None:
        light = self.light
        if not light:
            return None
        lux = self.engine._lux_value(light.get("sensor"))
        return None if lux is None else lux >= float(light.get("threshold", 50))

    @property
    def extra_state_attributes(self) -> dict:
        light = self.light or {}
        return {"sensor": light.get("sensor"), "threshold_lx": light.get("threshold")}
