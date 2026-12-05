"""Switches of a HottoH stove."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from hottohpy import Hottoh

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HottohConfigEntry, HottohCoordinator
from .entity import HottohEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class HottohSwitchDescription(SwitchEntityDescription):
    """Describe a HottoH switch."""

    is_on_fn: Callable[[Hottoh], bool]
    on_fn: Callable[[Hottoh], object]
    off_fn: Callable[[Hottoh], object]


SWITCHES = [
    HottohSwitchDescription(
        key="is_on",
        translation_key="power",
        is_on_fn=lambda api: api.get_is_on(),
        on_fn=lambda api: api.set_on(),
        off_fn=lambda api: api.set_off(),
    ),
    HottohSwitchDescription(
        key="is_eco_mode",
        translation_key="eco_mode",
        icon="mdi:leaf",
        is_on_fn=lambda api: api.get_eco_mode(),
        on_fn=lambda api: api.set_eco_mode_on(),
        off_fn=lambda api: api.set_eco_mode_off(),
    ),
    HottohSwitchDescription(
        key="is_chrono_mode",
        translation_key="chrono_mode",
        icon="mdi:calendar-clock",
        is_on_fn=lambda api: api.get_chrono_mode(),
        on_fn=lambda api: api.set_chrono_mode_on(),
        off_fn=lambda api: api.set_chrono_mode_off(),
    ),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HottohConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the switches."""
    async_add_entities(
        HottohSwitch(entry.runtime_data, description) for description in SWITCHES
    )


class HottohSwitch(HottohEntity, SwitchEntity):
    """A switch of the stove."""

    entity_description: HottohSwitchDescription

    def __init__(
        self, coordinator: HottohCoordinator, description: HottohSwitchDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        return self._optimistic("is_on", self.entity_description.is_on_fn(self.api))

    @property
    def icon(self) -> str | None:
        if self.entity_description.key == "is_on":
            return "mdi:fireplace" if self.is_on else "mdi:fireplace-off"
        return self.entity_description.icon

    # hottohpy only queues the command (non blocking): safe in the event loop.
    async def async_turn_on(self, **kwargs: Any) -> None:
        self.entity_description.on_fn(self.api)
        self._set_pending("is_on", True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.entity_description.off_fn(self.api)
        self._set_pending("is_on", False)
