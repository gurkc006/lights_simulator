"""Sensors: status, start, end, lights on, log, sun."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import SUN_EVENT_SUNRISE, SUN_EVENT_SUNSET
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .entity import SimulatorEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add_entities: AddEntitiesCallback) -> None:
    m = hass.data[DOMAIN][entry.entry_id]
    add_entities([
        TextSensor(m, "state", "Status", "mdi:home-lightbulb-outline", lambda m: m.state_text()),
        TextSensor(m, "start", "Start", "mdi:clock-start", lambda m: m.start_text()),
        EndTonight(m),
        LightsOn(m),
        LastAction(m),
        TextSensor(m, "sunrise", "Sunrise", "mdi:weather-sunset-up",
              lambda m: m.sun_text(SUN_EVENT_SUNRISE)),
        TextSensor(m, "sunset", "Sunset", "mdi:weather-sunset-down",
              lambda m: m.sun_text(SUN_EVENT_SUNSET)),
    ])


class TextSensor(SimulatorEntity, SensorEntity):
    """Text sensor computed by the engine."""

    def __init__(self, engine, key, name, icon, reader) -> None:
        super().__init__(engine, key, name)
        self._attr_icon = icon
        self._reader = reader

    @property
    def native_value(self) -> str:
        return str(self._reader(self.engine))[:255]


class EndTonight(SimulatorEntity, SensorEntity):
    """End drawn at random for the evening."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:clock-end"

    def __init__(self, engine) -> None:
        super().__init__(engine, "end_tonight", "End tonight")

    @property
    def native_value(self) -> datetime | None:
        return self.engine._displayed_evening_end(dt_util.now())


class LightsOn(SimulatorEntity, SensorEntity):
    """Lights turned on by the simulator and remaining time (for a badge)."""

    _attr_icon = "mdi:lightbulb-group"

    def __init__(self, engine) -> None:
        super().__init__(engine, "lit_lights", "Lights on")

    @property
    def native_value(self) -> str:
        return self.engine.lights_text()[:255]

    @property
    def extra_state_attributes(self) -> dict:
        return {"lights": self.engine.lit_lights(), "count": len(self.engine.active_lights)}


class LastAction(SimulatorEntity, SensorEntity):
    """Last log line (the last 10 as an attribute)."""

    _attr_icon = "mdi:text-box-outline"

    def __init__(self, engine) -> None:
        super().__init__(engine, "last_action", "Last action")

    @property
    def native_value(self) -> str | None:
        if not self.engine.log:
            return None
        line = self.engine.log[0]
        clock_time = dt_util.as_local(dt_util.parse_datetime(line["t"])).strftime("%H:%M")
        return f"{clock_time} · {line['text']}"[:255]

    @property
    def extra_state_attributes(self) -> dict:
        return {"log": self.engine.log[:10]}
