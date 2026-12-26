"""Common base of the Lights Simulator entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, DEVICE_NAME, PANEL_URL, SIGNAL_UPDATE, VERSION
from .engine import Engine


class SimulatorEntity(Entity):
    """Entity attached to the "Lights Simulator" device, updated by the engine."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, engine: Engine, key: str, name: str) -> None:
        self.engine = engine
        self._attr_unique_id = f"{engine.entry.entry_id}_{key}"
        self._attr_name = name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, engine.entry.entry_id)},
            name=DEVICE_NAME,
            manufacturer="akoonet",
            model="Presence simulation",
            sw_version=VERSION,
            # "Visit" link on the device page: opens the panel even when it is hidden
            configuration_url=f"homeassistant://{PANEL_URL}",
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_UPDATE.format(self.engine.entry.entry_id), self.async_write_ha_state
            )
        )


class SimulatorLightEntity(SimulatorEntity):
    """Entity specific to one light."""

    def __init__(self, engine: Engine, light: dict, key: str, name: str) -> None:
        super().__init__(engine, f"light_{light['id']}_{key}", name)
        self.light_id = light["id"]

    @property
    def light(self) -> dict | None:
        return self.engine.light(self.light_id)

    async def update_light(self, **values) -> None:
        """Change a setting of the light (without reloading)."""
        settings = self.engine.settings
        for light in settings["lights"]:
            if light["id"] == self.light_id:
                light.update(values)
        await self.engine.async_update_settings(settings)
