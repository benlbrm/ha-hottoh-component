"""Base entity for the HottoH integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import HottohCoordinator


class HottohEntity(CoordinatorEntity[HottohCoordinator]):
    """Entity of a HottoH stove, updated by push."""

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

    @property
    def available(self) -> bool:
        return self.api.is_connected() and self.api.has_data()
