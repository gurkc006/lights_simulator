"""Mode selector."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MODE_LABELS, MODES
from .entity import SimulatorEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add_entities: AddEntitiesCallback) -> None:
    add_entities([ModeSelect(hass.data[DOMAIN][entry.entry_id])])


class ModeSelect(SimulatorEntity, SelectEntity):
    """Off, Auto (alarm or people) or Forced."""

    _attr_icon = "mdi:home-lightbulb"

    def __init__(self, engine) -> None:
        super().__init__(engine, "mode", "Mode")
        self._attr_options = [MODE_LABELS[m] for m in MODES]

    @property
    def current_option(self) -> str:
        return MODE_LABELS[self.engine.mode]

    async def async_select_option(self, option: str) -> None:
        mode = next(m for m, label in MODE_LABELS.items() if label == option)
        await self.engine.async_change_mode(mode)
