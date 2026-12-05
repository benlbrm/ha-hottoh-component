"""Binary sensors of a HottoH stove."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HottohConfigEntry
from .entity import HottohEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HottohConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensors available on this stove."""
    coordinator = entry.runtime_data
    if coordinator.api.isPumpEnabled():
        async_add_entities([HottohWaterPump(coordinator, "water_pump")])


class HottohWaterPump(HottohEntity, BinarySensorEntity):
    """Water pump of a hydro stove."""

    _attr_translation_key = "water_pump"
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:pump"

    @property
    def is_on(self) -> bool:
        return self.api.get_water_pump()
