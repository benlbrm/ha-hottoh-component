"""Push coordinator for the HottoH integration."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from hottohpy import Hottoh

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import CONNECT_TIMEOUT, DISCONNECT_TIMEOUT, DOMAIN

_LOGGER = logging.getLogger(__name__)

type HottohConfigEntry = ConfigEntry[HottohCoordinator]


def entry_config(entry: ConfigEntry) -> dict[str, Any]:
    """Entry data overridden by its options (None options are ignored)."""
    options = {k: v for k, v in entry.options.items() if v is not None}
    return {**entry.data, **options}


class CannotConnect(HomeAssistantError):
    """Error to indicate we cannot connect."""


async def async_connect(hass: HomeAssistant, api: Hottoh) -> str:
    """Open the connection and wait for the first data frame.

    Returns the stove name. On failure the connection is released, because
    the wifi module accepts a single client.
    """
    api.connect()  # starts the client thread, does not block
    try:
        async with asyncio.timeout(CONNECT_TIMEOUT):
            while not (api.is_connected() and api.has_data() and api.get_name()):
                await asyncio.sleep(0.2)
    except TimeoutError as err:
        await async_disconnect(hass, api)
        raise CannotConnect(f"No data from the stove {api.address}:{api.port}") from err
    return api.get_name()


async def async_disconnect(hass: HomeAssistant, api: Hottoh) -> None:
    """Close the connection and wait until it is released."""
    _LOGGER.debug("Disconnect Hottoh %s", api.address)
    await hass.async_add_executor_job(api.disconnect, DISCONNECT_TIMEOUT)


class HottohCoordinator(DataUpdateCoordinator[None]):
    """Relay the push notifications of hottohpy to the entities.

    The library keeps polling the stove in its own thread; entities read the
    last values from the library, this coordinator only tells them when to.
    """

    config_entry: HottohConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: HottohConfigEntry, api: Hottoh
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=None,
            always_update=True,
        )
        self.api = api
        self.stove_name: str = api.get_name()

    async def _async_update_data(self) -> None:
        """Nothing to fetch: data is pushed by the library."""

    @callback
    def async_start_listening(self) -> None:
        """Subscribe to the library notifications."""
        loop = self.hass.loop

        def _on_change() -> None:
            # Called from the hottohpy thread.
            if not loop.is_closed():
                loop.call_soon_threadsafe(self._handle_push)

        self.config_entry.async_on_unload(self.api.add_listener(_on_change))

    @callback
    def _handle_push(self) -> None:
        self.async_set_updated_data(None)
