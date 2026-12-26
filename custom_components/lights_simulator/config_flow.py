"""Setup flow of Lights Simulator."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.util import slugify

from .const import ALARM_DOMAINS, TRIGGER_ALARM, TRIGGER_EITHER, TRIGGER_PEOPLE, TRIGGERS, DOMAIN, DEVICE_NAME, default_light, default_settings


def lights_from_entities(hass: HomeAssistant, entities: list[str]) -> list[dict]:
    """Create the list of lights from the selected light entities."""
    lights, ids = [], set()
    for entity_id in entities:
        state = hass.states.get(entity_id)
        name = str(state.attributes.get("friendly_name")) if state else entity_id.split(".", 1)[1]
        base = slugify(name) or slugify(entity_id.split(".", 1)[1])
        light_id, n = base, 2
        while light_id in ids:
            light_id, n = f"{base}_{n}", n + 1
        ids.add(light_id)
        lights.append(default_light(light_id, entity_id, name))
    return lights


class LightsSimulatorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Single instance: trigger and lights."""

    VERSION = 3  # 2: English setting names, 3: profiles

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> LightsSimulatorOptionsFlow:
        """The "Configure" button of the integration."""
        return LightsSimulatorOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """First and only step."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        errors: dict[str, str] = {}
        if user_input is not None:
            trigger = user_input["trigger"]
            alarm = user_input.get("alarm")
            people = user_input.get("people") or []
            if trigger in (TRIGGER_ALARM, TRIGGER_EITHER) and not alarm:
                errors["alarm"] = "alarm_required"
            if trigger in (TRIGGER_PEOPLE, TRIGGER_EITHER) and not people:
                errors["people"] = "people_required"
            if not user_input.get("lights"):
                errors["lights"] = "lights_required"
            if not errors:
                settings = default_settings()
                settings.update(trigger=trigger, alarm=alarm, people=people)
                settings["lights"] = lights_from_entities(self.hass, user_input["lights"])
                return self.async_create_entry(title=DEVICE_NAME, data={}, options=settings)

        fields: dict[Any, Any] = {
            vol.Required("trigger", default=TRIGGER_ALARM): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=TRIGGERS, translation_key="trigger",
                    mode=selector.SelectSelectorMode.LIST,
                )
            ),
            vol.Optional("alarm"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=ALARM_DOMAINS)
            ),
            vol.Optional("people"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="person", multiple=True)
            ),
            vol.Required("lights"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="light", multiple=True)
            ),
        }
        return self.async_show_form(
            step_id="user", data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), user_input or {}),
            errors=errors,
        )


class LightsSimulatorOptionsFlow(OptionsFlow):
    """The "Configure" button: show the panel in the sidebar.

    All other settings are made in the Lights Simulator panel.
    """

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        options = self.config_entry.options
        if user_input is not None:
            return self.async_create_entry(data={**options, "show_in_sidebar": user_input["show_in_sidebar"]})
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Required("show_in_sidebar", default=options.get("show_in_sidebar", True)): selector.BooleanSelector(),
            }),
        )
