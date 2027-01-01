"""Config flow for PocketSync."""

from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components.webhook import (
    async_generate_id,
    async_generate_path,
    async_generate_url,
)
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.network import NoURLAvailableError
from homeassistant.util.unit_system import METRIC_SYSTEM

from .const import (
    CONF_DEVICE_ID,
    CONF_DISTANCE_UNIT,
    CONF_ENERGY_UNIT,
    CONF_HYDRATION_UNIT,
    CONF_NAME,
    CONF_TEMPERATURE_UNIT,
    CONF_WEBHOOK_ID,
    CONF_WEIGHT_UNIT,
    DEFAULT_OPTIONS_METRIC,
    DOMAIN,
)

UNIT_CHOICES = {
    CONF_WEIGHT_UNIT: ["lb", "kg"],
    CONF_DISTANCE_UNIT: ["mi", "km"],
    CONF_TEMPERATURE_UNIT: ["degF", "degC"],
    CONF_ENERGY_UNIT: ["kcal", "kJ"],
    CONF_HYDRATION_UNIT: ["fl_oz", "L"],
}


def _webhook_placeholders(hass: HomeAssistant, webhook_id: str) -> dict[str, str]:
    """Return the webhook ID and URL for a form's description."""
    try:
        url = async_generate_url(hass, webhook_id)
    except NoURLAvailableError:
        url = async_generate_path(webhook_id)
    return {"webhook_id": webhook_id, "webhook_url": url}


class AppleHealthKitConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for PocketSync."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> AppleHealthKitOptionsFlowHandler:
        """Return the options flow."""
        return AppleHealthKitOptionsFlowHandler()

    async def async_step_user(self, user_input: dict | None = None) -> ConfigFlowResult:
        """Handle the initial step."""
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            device_id = user_input.get(CONF_DEVICE_ID) or ""
            webhook_id = async_generate_id()
            await self.async_set_unique_id(webhook_id)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=name,
                data={
                    CONF_NAME: name,
                    CONF_DEVICE_ID: device_id,
                    CONF_WEBHOOK_ID: webhook_id,
                },
                options=self._initial_options(),
                description_placeholders=_webhook_placeholders(self.hass, webhook_id),
            )

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): cv.string,
                vol.Optional(CONF_DEVICE_ID, default=""): cv.string,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
        )

    def _initial_options(self) -> dict:
        units = getattr(self.hass.config, "units", None)
        is_metric = False
        if units is not None:
            # Support HA versions where UnitSystem lacks is_metric
            is_metric = (
                getattr(units, "is_metric", None)
                or units is METRIC_SYSTEM
                or getattr(units, "name", None) == "metric"
            )
        defaults = DEFAULT_OPTIONS_METRIC.copy()
        if is_metric:
            defaults[CONF_WEIGHT_UNIT] = "kg"
            defaults[CONF_DISTANCE_UNIT] = "km"
            defaults[CONF_TEMPERATURE_UNIT] = "degC"
            defaults[CONF_ENERGY_UNIT] = "kJ"
            defaults[CONF_HYDRATION_UNIT] = "L"
        return defaults


class AppleHealthKitOptionsFlowHandler(config_entries.OptionsFlow):
    """Handle options for unit preferences."""

    async def async_step_init(self, user_input: dict | None = None) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        opts = {**DEFAULT_OPTIONS_METRIC, **self.config_entry.options}
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(option, default=opts[option]): vol.In(units)
                    for option, units in UNIT_CHOICES.items()
                }
            ),
            description_placeholders=_webhook_placeholders(
                self.hass, self.config_entry.data[CONF_WEBHOOK_ID]
            ),
        )
