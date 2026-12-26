"""Sidebar panel: registration, showing or hiding it in the sidebar."""

from __future__ import annotations

from homeassistant.components import panel_custom
from homeassistant.components.frontend import async_remove_panel
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN, PANEL_ELEMENT, PANEL_ICON, PANEL_TITLE, PANEL_URL, STATIC_URL, VERSION

VISIBLE_KEY = f"{DOMAIN}_panel_visible"


def visible_in_options(entry: ConfigEntry) -> bool:
    """"Show in sidebar" setting (on by default)."""
    return bool(entry.options.get("show_in_sidebar", True))


async def async_install_panel(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Register the panel, visible in the sidebar or not.

    When hidden, the panel stays available at /lights-simulator (Lovelace card,
    "Configure" button of the integration).
    """
    visible = visible_in_options(entry)
    if hass.data.get(VISIBLE_KEY) is not None:
        if hass.data[VISIBLE_KEY] == visible:
            return
        async_remove_panel(hass, PANEL_URL)
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name=PANEL_ELEMENT,
        frontend_url_path=PANEL_URL,
        module_url=f"{STATIC_URL}/{PANEL_ELEMENT}.js?v={VERSION}",
        sidebar_title=PANEL_TITLE if visible else None,
        sidebar_icon=PANEL_ICON if visible else None,
        require_admin=False,
        config={"entry_id": entry.entry_id},
    )
    hass.data[VISIBLE_KEY] = visible


def async_uninstall_panel(hass: HomeAssistant) -> None:
    """Remove the panel (integration unload)."""
    if hass.data.pop(VISIBLE_KEY, None) is not None:
        async_remove_panel(hass, PANEL_URL)
