"""Base entity for the HottoH integration."""

from __future__ import annotations

import time
from typing import Any

from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, OPTIMISTIC_TIMEOUT
from .coordinator import HottohCoordinator


class HottohEntity(CoordinatorEntity[HottohCoordinator]):
    """Entity of a HottoH stove, updated by push.

    The stove takes a few seconds to apply a command. Meanwhile the entity
    shows the requested value (optimistic state), until the stove reports it
    or OPTIMISTIC_TIMEOUT expires; then the value of the stove is shown again.
    """

    _attr_has_entity_name = True

    def __init__(self, coordinator: HottohCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self.api = coordinator.api
        # Same unique_id as previous versions, to keep entity ids and history.
        self._attr_unique_id = f"{coordinator.stove_name}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.stove_name)},
            name=coordinator.stove_name,
            manufacturer=self.api.get_manufacturer(),
            model=self.api.get_manufacturer(),
            sw_version=self.api.get_firmware(),
        )
        # attribute -> (requested value, deadline)
        self._pending: dict[str, tuple[Any, float]] = {}
        self._cancel_expiry: dict[str, CALLBACK_TYPE] = {}

    @property
    def available(self) -> bool:
        return self.api.is_connected() and self.api.has_data()

    async def async_will_remove_from_hass(self) -> None:
        for cancel in self._cancel_expiry.values():
            cancel()
        self._cancel_expiry.clear()
        await super().async_will_remove_from_hass()

    @callback
    def _set_pending(self, attribute: str, value: Any) -> None:
        """Show value for attribute until the stove reports it."""
        self._pending[attribute] = (value, time.monotonic() + OPTIMISTIC_TIMEOUT)
        if cancel := self._cancel_expiry.pop(attribute, None):
            cancel()

        @callback
        def _expire(_now: Any) -> None:
            self._cancel_expiry.pop(attribute, None)
            # The stove did not confirm: show its value again.
            self._pending.pop(attribute, None)
            self.async_write_ha_state()

        self._cancel_expiry[attribute] = async_call_later(
            self.hass, OPTIMISTIC_TIMEOUT, _expire
        )
        self.async_write_ha_state()

    def _optimistic(self, attribute: str, actual: Any) -> Any:
        """Return the pending value of attribute, or the stove value."""
        if (pending := self._pending.get(attribute)) is None:
            return actual
        value, deadline = pending
        if _same(actual, value) or time.monotonic() >= deadline:
            self._pending.pop(attribute, None)
            if cancel := self._cancel_expiry.pop(attribute, None):
                cancel()
            return actual
        return value


def _same(actual: Any, requested: Any) -> bool:
    if isinstance(actual, (int, float)) and isinstance(requested, (int, float)):
        return abs(float(actual) - float(requested)) < 0.01
    return actual == requested
