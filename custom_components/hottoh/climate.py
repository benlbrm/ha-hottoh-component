"""Climate entity of a HottoH stove."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    PRESET_AWAY,
    PRESET_COMFORT,
    PRESET_ECO,
    PRESET_NONE,
    FAN_AUTO,
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, PRECISION_HALVES, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import (
    CONF_AWAY_TEMP,
    CONF_COMFORT_TEMP,
    CONF_ECO_TEMP,
    DEFAULT_FAN_MAX,
    DOMAIN,
)
from .coordinator import HottohConfigEntry, HottohCoordinator, entry_config
from .entity import HottohEntity

PARALLEL_UPDATES = 0

# Home Assistant 2026.12 renamed the temperatures of climate entities to
# native_*, the old names are deprecated (removed in 2027.11).
_HAS_NATIVE_API = hasattr(ClimateEntity, "native_temperature_unit")


# hottohpy get_action() -> HVACAction
_ACTIONS = {
    "off": HVACAction.OFF,
    "heating": HVACAction.HEATING,
    "idle": HVACAction.IDLE,
    "stopping": HVACAction.IDLE,
    "check": HVACAction.PREHEATING,
    "clean_all": HVACAction.PREHEATING,
    "loading": HVACAction.PREHEATING,
    "waiting": HVACAction.PREHEATING,
    "ignition": HVACAction.PREHEATING,
    "stabilization": HVACAction.PREHEATING,
}

# preset -> (config key, eco mode)
_PRESETS = {
    PRESET_AWAY: (CONF_AWAY_TEMP, True),
    PRESET_ECO: (CONF_ECO_TEMP, True),
    PRESET_COMFORT: (CONF_COMFORT_TEMP, False),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HottohConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the climate entity."""
    conf = entry_config(entry)
    presets = {
        preset: (float(conf[key]), eco)
        for preset, (key, eco) in _PRESETS.items()
        if conf.get(key) is not None
    }
    async_add_entities([HottohClimate(entry.runtime_data, presets)])


class HottohClimate(HottohEntity, ClimateEntity, RestoreEntity):
    """The stove as a thermostat."""

    _attr_name = None
    _attr_translation_key = "stove"
    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.OFF]
    # The stove accepts 5-55 °C; keep a sensible range for a room.
    _attr_min_temp = 15
    _attr_max_temp = 30
    _attr_target_temperature_step = PRECISION_HALVES
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_preset_mode = PRESET_NONE

    def __init__(
        self,
        coordinator: HottohCoordinator,
        presets: dict[str, tuple[float, bool]],
    ) -> None:
        super().__init__(coordinator, "climate")
        # Unique id of previous versions.
        self._attr_unique_id = DOMAIN + coordinator.stove_name
        self._presets = presets
        self._attr_preset_modes = [PRESET_NONE, *presets]
        features = (
            ClimateEntityFeature.TARGET_TEMPERATURE
            | ClimateEntityFeature.TURN_OFF
            | ClimateEntityFeature.TURN_ON
        )
        if presets:
            features |= ClimateEntityFeature.PRESET_MODE
        if self.api.getFanNumber() >= 1:
            features |= ClimateEntityFeature.FAN_MODE
        self._attr_supported_features = features

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (old_state := await self.async_get_last_state()) is not None:
            preset = old_state.attributes.get("preset_mode")
            if preset in self._attr_preset_modes:
                self._attr_preset_mode = preset

    @property
    def native_current_temperature(self) -> float:
        return self.api.get_temperature_room_1()

    @property
    def native_target_temperature(self) -> float:
        return self._optimistic(
            "target_temperature", self.api.get_set_temperature_room_1()
        )

    if not _HAS_NATIVE_API:
        # Home Assistant < 2026.12 only knows the names without native_.
        _attr_temperature_unit = UnitOfTemperature.CELSIUS
        current_temperature = native_current_temperature
        target_temperature = native_target_temperature

    @property
    def hvac_mode(self) -> HVACMode:
        actual = HVACMode.HEAT if self.api.get_mode() == "on" else HVACMode.OFF
        return self._optimistic("hvac_mode", actual)

    @property
    def hvac_action(self) -> HVACAction:
        action = _ACTIONS.get(self.api.get_action())
        if action is not None:
            return action
        # Alarms (no pellet, ignition failed...): stove not heating.
        return HVACAction.IDLE if self.hvac_mode == HVACMode.HEAT else HVACAction.OFF

    @property
    def icon(self) -> str:
        return (
            "mdi:fireplace" if self.hvac_mode == HVACMode.HEAT else "mdi:fireplace-off"
        )

    def _fan_max(self) -> int:
        return int(self.api.get_set_max_speed_fan_1() or DEFAULT_FAN_MAX)

    @property
    def fan_modes(self) -> list[str]:
        # The stove (and its mobile app) uses the level above the maximum as
        # AUTO: the stove manages the fan speed by itself.
        return [str(level) for level in range(self._fan_max() + 1)] + [FAN_AUTO]

    @property
    def fan_mode(self) -> str:
        level = int(self.api.get_set_speed_fan_1())
        actual = FAN_AUTO if level == self._fan_max() + 1 else str(level)
        return self._optimistic("fan_mode", actual)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (temperature := kwargs.get(ATTR_TEMPERATURE)) is not None:
            self.api.set_temperature(temperature)
            # Manual setpoint: no preset applies anymore.
            self._attr_preset_mode = PRESET_NONE
            self._set_pending("target_temperature", float(temperature))

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode in self._presets:
            temperature, eco = self._presets[preset_mode]
            self.api.set_temperature(temperature)
            if eco:
                self.api.set_eco_mode_on()
            else:
                self.api.set_eco_mode_off()
            self._attr_preset_mode = preset_mode
            self._set_pending("target_temperature", temperature)
            return
        self._attr_preset_mode = preset_mode
        self.async_write_ha_state()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.HEAT:
            self.api.set_on()
        elif hvac_mode == HVACMode.OFF:
            self.api.set_off()
        else:
            return
        self._set_pending("hvac_mode", hvac_mode)

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        level = self._fan_max() + 1 if fan_mode == FAN_AUTO else int(fan_mode)
        self.api.set_speed_fan_1(level)
        self._set_pending("fan_mode", fan_mode)
