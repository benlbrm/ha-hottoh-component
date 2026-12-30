"""Sensors of a HottoH stove."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import logging
from typing import Any

from hottohpy import Hottoh

from homeassistant.components.climate import FAN_AUTO
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import ALARM_CODES, DEFAULT_FAN_MAX
from .coordinator import HottohConfigEntry, HottohCoordinator
from .entity import HottohEntity

PARALLEL_UPDATES = 0

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class HottohSensorDescription(SensorEntityDescription):
    """Describe a HottoH sensor.

    The value is read with hottohpy ``get_<key>()``; ``get_set_<key>``,
    ``get_set_min_<key>`` and ``get_set_max_<key>``, when they exist, are
    exposed as attributes.
    """

    enabled_fn: Callable[[Hottoh], bool] = lambda api: True
    value_fn: Callable[[Hottoh], Any] | None = None
    attributes_fn: Callable[[Hottoh], dict[str, Any]] | None = None
    with_setpoints: bool = True


def _temperature(key: str, icon: str, **kwargs: Any) -> HottohSensorDescription:
    return HottohSensorDescription(
        key=key,
        translation_key=key,
        icon=icon,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        **kwargs,
    )


def _percent(key: str, translation_key: str, icon: str, **kwargs: Any):
    return HottohSensorDescription(
        key=key,
        translation_key=translation_key,
        icon=icon,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        **kwargs,
    )


# Values returned by hottohpy get_action().
ACTION_OPTIONS = [
    "off",
    "check",
    "clean_all",
    "loading",
    "waiting",
    "ignition",
    "stabilization",
    "heating",
    "stopping",
    "idle",
    "low_pellet",
    "end_pellet",
    "anti_freeze",
    "error_ignition_failed",
    "error_cover_open",
    "error_no_pellet",
    "error_flame_stop",
    "alarm",
    "not_connected",
]

_unknown_actions: set[str] = set()


def _fan_level(index: int) -> Callable[[Hottoh], int | str]:
    """Speed level of a fan: a step, not a percentage."""

    def value(api: Hottoh) -> int | str:
        level = int(getattr(api, f"get_speed_fan_{index}")())
        # Same rule as the fan 1 select and the climate entity: auto is max + 1.
        if index == 1:
            maximum = int(api.get_set_max_speed_fan_1() or DEFAULT_FAN_MAX)
            if level == maximum + 1:
                return FAN_AUTO
        return level

    return value


def _action(api: Hottoh) -> str | None:
    """Stove action, None for a state this version does not know."""
    action = api.get_action()
    if action in ACTION_OPTIONS:
        return action
    alarm = str(action).isdigit() and int(action) in ALARM_CODES
    if action not in _unknown_actions:
        _unknown_actions.add(action)
        _LOGGER.warning(
            "Unknown stove state %s, please report it at "
            "https://github.com/benlbrm/ha-hottoh-component/issues",
            action,
        )
    return "alarm" if alarm else None


def _action_attributes(api: Hottoh) -> dict[str, Any]:
    """The value given by hottohpy: the raw code for an unmapped state."""
    return {"raw_state": api.get_action()}


def _wifi(api: Hottoh) -> float | None:
    try:
        return float(api.get_wifi())
    except (TypeError, ValueError):
        return None


SENSORS: list[HottohSensorDescription] = [
    HottohSensorDescription(
        key="action",
        translation_key="action",
        icon="mdi:information-outline",
        device_class=SensorDeviceClass.ENUM,
        options=ACTION_OPTIONS,
        value_fn=_action,
        attributes_fn=_action_attributes,
        with_setpoints=False,
    ),
    _temperature("smoke_temperature", "mdi:smoke"),
    HottohSensorDescription(
        key="speed_fan_smoke",
        translation_key="speed_fan_smoke",
        icon="mdi:fan",
        # "g/m" in previous versions: giri/minuto.
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    _temperature(
        "temperature_room_1",
        "mdi:thermometer",
        enabled_fn=lambda api: api.isTempRoom1Enabled(),
    ),
    _temperature(
        "temperature_room_2",
        "mdi:thermometer",
        enabled_fn=lambda api: api.isTempRoom2Enabled(),
    ),
    _temperature(
        "temperature_room_3",
        "mdi:thermometer",
        enabled_fn=lambda api: api.isTempRoom3Enabled(),
    ),
    _temperature(
        "water_temperature",
        "mdi:water-boiler",
        enabled_fn=lambda api: api.isTempWaterEnabled(),
    ),
    *(
        sensor
        for index in (1, 2, 3)
        for sensor in (
            HottohSensorDescription(
                key=f"speed_fan_{index}",
                translation_key="speed_fan",
                icon="mdi:fan",
                value_fn=_fan_level(index),
                # Fan 1 can read "auto", so it is not a measurement.
                state_class=None if index == 1 else SensorStateClass.MEASUREMENT,
                translation_placeholders={"index": str(index)},
                enabled_fn=lambda api, i=index: api.getFanNumber() >= i,
            ),
            _percent(
                f"air_ex_{index}",
                "air_ex",
                "mdi:air-filter",
                translation_placeholders={"index": str(index)},
                enabled_fn=lambda api, i=index: api.getFanNumber() >= i,
            ),
        )
    ),
    _percent("power_level", "power_level", "mdi:fire"),
    HottohSensorDescription(
        key="wifi",
        translation_key="wifi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=_wifi,
        with_setpoints=False,
    ),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HottohConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors available on this stove."""
    coordinator = entry.runtime_data
    async_add_entities(
        HottohSensor(coordinator, description)
        for description in SENSORS
        if description.enabled_fn(coordinator.api)
    )


class HottohSensor(HottohEntity, SensorEntity):
    """A measure of the stove."""

    entity_description: HottohSensorDescription

    def __init__(
        self, coordinator: HottohCoordinator, description: HottohSensorDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    def _read(self, prefix: str) -> Any:
        getter = getattr(self.api, f"{prefix}{self.entity_description.key}", None)
        return getter() if getter is not None else None

    @property
    def native_value(self) -> Any:
        if self.entity_description.value_fn is not None:
            return self.entity_description.value_fn(self.api)
        return self._read("get_")

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attributes_fn is not None:
            return self.entity_description.attributes_fn(self.api)
        if not self.entity_description.with_setpoints:
            return None
        attributes = {
            name: value
            for name, prefix in (
                ("set_value", "get_set_"),
                ("min_value", "get_set_min_"),
                ("max_value", "get_set_max_"),
            )
            if (value := self._read(prefix)) is not None
        }
        return attributes or None
