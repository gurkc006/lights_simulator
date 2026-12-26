"""Lights Simulator: presence simulation using lights."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from . import websocket
from .const import (
    CARD_ELEMENT,
    DOMAIN,
    STATIC_URL,
    VERSION,
)
from .engine import Engine
from .panel import async_install_panel, async_uninstall_panel

PLATFORMS = [Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SELECT, Platform.SENSOR, Platform.SWITCH]
FRONTEND_KEY = f"{DOMAIN}_frontend"

_LOGGER = logging.getLogger(__name__)


async def _prepare_frontend(hass: HomeAssistant) -> None:
    """Panel and card files (only once per HA start)."""
    if hass.data.get(FRONTEND_KEY):
        return
    folder = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(folder), False)]
    )
    add_extra_js_url(hass, f"{STATIC_URL}/{CARD_ELEMENT}.js?v={VERSION}")
    websocket.async_register(hass)
    hass.data[FRONTEND_KEY] = True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Start the simulator."""
    await _prepare_frontend(hass)
    engine = Engine(hass, entry)
    await engine.async_start()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = engine

    await async_install_panel(hass, entry)
    # Options changed (panel or "Configure" button): the sidebar follows
    entry.async_on_unload(entry.add_update_listener(_options_changed))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _options_changed(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Show or hide the panel in the sidebar if the setting changed."""
    await async_install_panel(hass, entry)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Stop the simulator without touching the lights (they resume on reload)."""
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        engine: Engine = hass.data[DOMAIN].pop(entry.entry_id)
        await engine.async_stop()
        async_uninstall_panel(hass)
    return ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Removal: turn off lights still on because of the simulator and delete its state."""
    store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
    data = await store.async_load() or {}
    for entity_id in data.get("active_lights", {}):
        try:
            await hass.services.async_call("light", "turn_off", {"entity_id": entity_id}, blocking=True)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Could not turn off %s during removal: %s", entity_id, err)
    await store.async_remove()
