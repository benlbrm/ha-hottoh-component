"""Number entities of a HottoH stove: power level and fan speeds."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from hottohpy import Hottoh

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEFAULT_FAN_MAX
from .coordinator import HottohConfigEntry, HottohCoordinator
from .entity import HottohEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class HottohNumberDescription(NumberEntityDescription):
    """Describe a HottoH number."""

    value_fn: Callable[[Hottoh], float]
    min_fn: Callable[[Hottoh], float]
    max_fn: Callable[[Hottoh], float]
    set_fn: Callable[[Hottoh, int], object]


def _or(value: float, default: float) -> float:
    return value if value else default


POWER_LEVEL = HottohNumberDescription(
    key="set_power_level",
    translation_key="power_level",
    icon="mdi:fire",
    native_step=1,
    mode=NumberMode.SLIDER,
    value_fn=lambda api: api.get_set_power_level(),
    min_fn=lambda api: _or(api.get_set_min_power_level(), 1),
    max_fn=lambda api: _or(api.get_set_max_power_level(), 5),
    set_fn=lambda api, value: api.set_power_level(value),
)


def _fan(index: int) -> HottohNumberDescription:
    return HottohNumberDescription(
        key=f"set_speed_fan_{index}",
        translation_key="fan_speed",
        translation_placeholders={"index": str(index)},
        icon="mdi:fan",
        native_step=1,
        mode=NumberMode.SLIDER,
        value_fn=lambda api: getattr(api, f"get_set_speed_fan_{index}")(),
        min_fn=lambda api: 0,
        max_fn=lambda api: _or(
            getattr(api, f"get_set_max_speed_fan_{index}")(), DEFAULT_FAN_MAX
        ),
        set_fn=lambda api, value: getattr(api, f"set_speed_fan_{index}")(value),
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HottohConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the number entities."""
    coordinator = entry.runtime_data
    descriptions = [POWER_LEVEL]
    descriptions += [
        _fan(index) for index in range(1, coordinator.api.getFanNumber() + 1)
    ]
    async_add_entities(
        HottohNumber(coordinator, description) for description in descriptions
    )


class HottohNumber(HottohEntity, NumberEntity):
    """A setting of the stove."""

    entity_description: HottohNumberDescription

    def __init__(
        self, coordinator: HottohCoordinator, description: HottohNumberDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float:
        return self._optimistic("value", self.entity_description.value_fn(self.api))

    @property
    def native_min_value(self) -> float:
        return self.entity_description.min_fn(self.api)

    @property
    def native_max_value(self) -> float:
        return self.entity_description.max_fn(self.api)

    async def async_set_native_value(self, value: float) -> None:
        self.entity_description.set_fn(self.api, int(value))
        self._set_pending("value", int(value))
