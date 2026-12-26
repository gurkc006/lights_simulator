"""Mode selector and one profile selector per light."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MODE_LABELS, MODES
from .entity import SimulatorEntity, SimulatorLightEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add_entities: AddEntitiesCallback) -> None:
    engine = hass.data[DOMAIN][entry.entry_id]
    add_entities([ModeSelect(engine), *(ProfileSelect(engine, l) for l in engine.settings["lights"])])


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


class ProfileSelect(SimulatorLightEntity, SelectEntity):
    """Profile of a light: how long, how often and when it is on."""

    _attr_icon = "mdi:account-clock-outline"

    def __init__(self, engine, light: dict) -> None:
        super().__init__(engine, light, "profile", f"{light['name']} profile")

    @property
    def options(self) -> list[str]:
        return [p["name"] for p in self.engine.settings["profiles"]]

    @property
    def current_option(self) -> str | None:
        settings = self.engine.settings
        profile_id = next((l["profile"] for l in settings["lights"] if l["id"] == self.light_id), None)
        return next((p["name"] for p in settings["profiles"] if p["id"] == profile_id), None)

    async def async_select_option(self, option: str) -> None:
        profile_id = next(p["id"] for p in self.engine.settings["profiles"] if p["name"] == option)
        await self.update_light(profile=profile_id)
