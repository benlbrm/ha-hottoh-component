"""The HottoH integration."""

from __future__ import annotations

from hottohpy import Hottoh
import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, PLATFORMS
from .coordinator import (
    CannotConnect,
    HottohConfigEntry,
    HottohCoordinator,
    async_connect,
    async_disconnect,
    entry_config,
)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_VALUE_SCHEMA = vol.Schema({vol.Required("value"): vol.Coerce(float)})

# Legacy services, kept for existing automations. Prefer the entities.
_VALUE_SERVICES = {
    "set_temperature": lambda api, v: api.set_temperature(v),
    "set_power_level": lambda api, v: api.set_power_level(int(v)),
    "set_speed_fan_1": lambda api, v: api.set_speed_fan_1(int(v)),
    "set_speed_fan_2": lambda api, v: api.set_speed_fan_2(int(v)),
    "set_speed_fan_3": lambda api, v: api.set_speed_fan_3(int(v)),
}
_SIMPLE_SERVICES = {
    "eco_mode_turn_on": lambda api: api.set_eco_mode_on(),
    "eco_mode_turn_off": lambda api: api.set_eco_mode_off(),
    "chrono_mode_turn_on": lambda api: api.set_chrono_mode_on(),
    "chrono_mode_turn_off": lambda api: api.set_chrono_mode_off(),
    "turn_on": lambda api: api.set_on(),
    "turn_off": lambda api: api.set_off(),
}


def _loaded_apis(hass: HomeAssistant) -> list[Hottoh]:
    return [
        entry.runtime_data.api
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the services (they act on every configured stove)."""

    for name, action in _VALUE_SERVICES.items():

        async def _value_service(call: ServiceCall, action=action) -> None:
            for api in _loaded_apis(hass):
                action(api, call.data["value"])

        hass.services.async_register(
            DOMAIN, name, _value_service, schema=SERVICE_VALUE_SCHEMA
        )

    for name, action in _SIMPLE_SERVICES.items():

        async def _simple_service(call: ServiceCall, action=action) -> None:
            for api in _loaded_apis(hass):
                action(api)

        hass.services.async_register(DOMAIN, name, _simple_service)

    return True


async def async_setup_entry(hass: HomeAssistant, entry: HottohConfigEntry) -> bool:
    """Set up HottoH from a config entry."""
    conf = entry_config(entry)
    api = Hottoh(address=conf[CONF_HOST], port=conf[CONF_PORT])

    try:
        await async_connect(hass, api)
    except CannotConnect as err:
        raise ConfigEntryNotReady(str(err)) from err

    coordinator = HottohCoordinator(hass, entry, api)
    entry.runtime_data = coordinator

    async def _async_stop(event: Event) -> None:
        await async_disconnect(hass, api)

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_stop)
    )
    entry.async_on_unload(entry.add_update_listener(_async_update_options))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.async_start_listening()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HottohConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await async_disconnect(hass, entry.runtime_data.api)
    return unload_ok


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: HottohConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Allow removing a stale device, e.g. one named after an older stove name."""
    return (DOMAIN, entry.runtime_data.stove_name) not in device.identifiers


async def _async_update_options(hass: HomeAssistant, entry: HottohConfigEntry) -> None:
    """Reload the entry when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)
