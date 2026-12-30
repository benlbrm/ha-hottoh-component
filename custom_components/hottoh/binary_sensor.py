"""Binary sensors of a HottoH stove."""

from __future__ import annotations

from typing import Any

from hottohpy.const import StoveRegisters

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import ALARM_CODES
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
    entities: list[BinarySensorEntity] = [HottohAlarm(coordinator, "alarm")]
    if coordinator.api.isPumpEnabled():
        entities.append(HottohWaterPump(coordinator, "water_pump"))
    async_add_entities(entities)


class HottohAlarm(HottohEntity, BinarySensorEntity):
    """On while the stove reports an alarm, named by hottohpy or not."""

    _attr_translation_key = "alarm"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def _code(self) -> int | None:
        """State code of the stove, None when it cannot be read."""
        try:
            return int(self.api.client._data[StoveRegisters.INDEX_STOVE_STATE])
        except (IndexError, TypeError, ValueError):
            return None

    @property
    def is_on(self) -> bool | None:
        code = self._code()
        return None if code is None else code in ALARM_CODES

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The alarm code, None without alarm."""
        code = self._code()
        return {"code": code if code in ALARM_CODES else None}


class HottohWaterPump(HottohEntity, BinarySensorEntity):
    """Water pump of a hydro stove."""

    _attr_translation_key = "water_pump"
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:pump"

    @property
    def is_on(self) -> bool:
        return self.api.get_water_pump()
