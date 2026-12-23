"""Select entities of a HottoH stove: fan speeds, with an "auto" option."""

from __future__ import annotations

from homeassistant.components.climate import FAN_AUTO
from homeassistant.components.select import SelectEntity
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEFAULT_FAN_MAX, DOMAIN
from .coordinator import HottohConfigEntry, HottohCoordinator
from .entity import HottohEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HottohConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the fan speed selects."""
    coordinator = entry.runtime_data
    indexes = range(1, coordinator.api.getFanNumber() + 1)

    # The fan settings used to be number entities (max = top speed, so the
    # "auto" value top + 1 could not be set): remove those old entities.
    registry = er.async_get(hass)
    for index in indexes:
        unique_id = f"{coordinator.stove_name}_set_speed_fan_{index}"
        if entity_id := registry.async_get_entity_id(
            Platform.NUMBER, DOMAIN, unique_id
        ):
            registry.async_remove(entity_id)

    async_add_entities(HottohFanSelect(coordinator, index) for index in indexes)


class HottohFanSelect(HottohEntity, SelectEntity):
    """Fan speed setting: 0 .. max; fan 1 also auto (sent as max + 1)."""

    _attr_translation_key = "fan_speed"
    _attr_icon = "mdi:fan"

    def __init__(self, coordinator: HottohCoordinator, index: int) -> None:
        super().__init__(coordinator, f"set_speed_fan_{index}")
        self._index = index
        self._attr_translation_placeholders = {"index": str(index)}

    def _fan_max(self) -> int:
        value = getattr(self.api, f"get_set_max_speed_fan_{self._index}")()
        return int(value or DEFAULT_FAN_MAX)

    @property
    def options(self) -> list[str]:
        levels = [str(level) for level in range(self._fan_max() + 1)]
        # Only fan 1 is known to support auto (as in the climate entity).
        return [*levels, FAN_AUTO] if self._index == 1 else levels

    @property
    def current_option(self) -> str | None:
        level = int(getattr(self.api, f"get_set_speed_fan_{self._index}")())
        # Same rule as the climate fan mode: auto is exactly max + 1.
        if self._index == 1 and level == self._fan_max() + 1:
            actual = FAN_AUTO
        else:
            actual = str(level)
        return self._optimistic("option", actual)

    async def async_select_option(self, option: str) -> None:
        level = self._fan_max() + 1 if option == FAN_AUTO else int(option)
        getattr(self.api, f"set_speed_fan_{self._index}")(level)
        self._set_pending("option", option)
