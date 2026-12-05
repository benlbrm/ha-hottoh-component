"""Config flow for the HottoH integration."""

from __future__ import annotations

import logging
from typing import Any

from hottohpy import Hottoh
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

from .const import (
    CONF_AWAY_TEMP,
    CONF_COMFORT_TEMP,
    CONF_ECO_TEMP,
    DEFAULT_AWAY_TEMP,
    DEFAULT_COMFORT_TEMP,
    DEFAULT_ECO_TEMP,
    DOMAIN,
    HOTTOH_DEFAULT_HOST,
    HOTTOH_DEFAULT_PORT,
)
from .coordinator import (
    entry_config,
    CannotConnect,
    HottohConfigEntry,
    async_connect,
    async_disconnect,
)

_LOGGER = logging.getLogger(__name__)

_TEMPERATURE = vol.All(vol.Coerce(float), vol.Range(min=5, max=35))


def _schema(values: dict[str, Any]) -> vol.Schema:
    # Previous versions could store None in the options.
    defaults = {key: value for key, value in values.items() if value is not None}
    return vol.Schema(
        {
            vol.Required(
                CONF_HOST, default=defaults.get(CONF_HOST, HOTTOH_DEFAULT_HOST)
            ): str,
            vol.Required(
                CONF_PORT, default=defaults.get(CONF_PORT, HOTTOH_DEFAULT_PORT)
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
            vol.Required(
                CONF_AWAY_TEMP, default=defaults.get(CONF_AWAY_TEMP, DEFAULT_AWAY_TEMP)
            ): _TEMPERATURE,
            vol.Required(
                CONF_COMFORT_TEMP,
                default=defaults.get(CONF_COMFORT_TEMP, DEFAULT_COMFORT_TEMP),
            ): _TEMPERATURE,
            vol.Required(
                CONF_ECO_TEMP, default=defaults.get(CONF_ECO_TEMP, DEFAULT_ECO_TEMP)
            ): _TEMPERATURE,
        }
    )


async def async_validate_connection(hass: HomeAssistant, host: str, port: int) -> str:
    """Check that the stove answers, return its name.

    The connection is always closed afterwards: the wifi module accepts a
    single client, the entry setup opens its own one.
    """
    api = Hottoh(address=host, port=port)
    try:
        return await async_connect(hass, api)
    finally:
        await async_disconnect(hass, api)


class HottohConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for HottoH."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered_host: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST]})
            try:
                name = await async_validate_connection(
                    self.hass, user_input[CONF_HOST], user_input[CONF_PORT]
                )
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(title=name, data=user_input)

        defaults = dict(user_input or {})
        if self._discovered_host and CONF_HOST not in defaults:
            defaults[CONF_HOST] = self._discovered_host
        return self.async_show_form(
            step_id="user", data_schema=_schema(defaults), errors=errors
        )

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        """Handle a wifi module found on the network."""
        await self.async_set_unique_id(format_mac(discovery_info.macaddress))
        self._abort_if_unique_id_configured(updates={CONF_HOST: discovery_info.ip})
        self._async_abort_entries_match({CONF_HOST: discovery_info.ip})
        self._discovered_host = discovery_info.ip
        self.context["title_placeholders"] = {"host": discovery_info.ip}
        return await self.async_step_user()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: HottohConfigEntry) -> OptionsFlow:
        """Get the options flow."""
        return HottohOptionsFlow()


class HottohOptionsFlow(OptionsFlow):
    """Change the connection or the preset temperatures."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            # The entry is reloaded by its update listener.
            return self.async_create_entry(data=user_input)

        defaults = entry_config(self.config_entry)
        return self.async_show_form(step_id="init", data_schema=_schema(defaults))
