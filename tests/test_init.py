"""Tests for the HottoH entities, push updates and lifecycle."""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hottoh.const import DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .fake_stove import FakeStove


async def _wait(predicate, timeout: float = 5) -> bool:
    for _ in range(int(timeout / 0.05)):
        if predicate():
            return True
        await asyncio.sleep(0.05)
    return False


def _entity_id(hass: HomeAssistant, platform: str, unique_id: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(platform, DOMAIN, unique_id)
    assert entity_id is not None, unique_id
    return entity_id


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_entities(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """Entities keep their unique ids and expose the stove values."""
    await _setup(hass, config_entry)

    climate = hass.states.get(_entity_id(hass, "climate", "hottohStove CMG"))
    assert climate.state == "heat"
    assert climate.attributes["current_temperature"] == 21.5
    assert climate.attributes["temperature"] == 20.0
    assert climate.attributes["hvac_action"] == "heating"
    assert climate.attributes["fan_modes"] == ["0", "1", "2", "3", "4", "5", "auto"]
    assert climate.attributes["fan_mode"] == "3"
    assert (climate.attributes["min_temp"], climate.attributes["max_temp"]) == (15, 30)

    smoke = hass.states.get(_entity_id(hass, "sensor", "Stove CMG_smoke_temperature"))
    assert smoke.state == "123.4"
    assert smoke.attributes["unit_of_measurement"] == "°C"
    assert hass.states.get(_entity_id(hass, "sensor", "Stove CMG_action")).state == (
        "heating"
    )
    # 2 fans: sensors and settings for both (#10).
    _entity_id(hass, "sensor", "Stove CMG_speed_fan_2")
    fan2 = hass.states.get(_entity_id(hass, "select", "Stove CMG_set_speed_fan_2"))
    assert fan2.state == "2"
    assert fan2.attributes["options"] == ["0", "1", "2", "3", "4", "5", "6"]
    assert not er.async_get(hass).async_get_entity_id(
        "select", DOMAIN, "Stove CMG_set_speed_fan_3"
    )
    power = hass.states.get(_entity_id(hass, "number", "Stove CMG_set_power_level"))
    assert power.attributes["min"] == 1
    assert power.attributes["max"] == 5

    assert hass.states.get(_entity_id(hass, "switch", "Stove CMG_is_on")).state == "on"
    assert (
        hass.states.get(_entity_id(hass, "switch", "Stove CMG_is_eco_mode")).state
        == "off"
    )
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_push_update(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """A change on the stove reaches HA without polling."""
    await _setup(hass, config_entry)
    entity_id = _entity_id(hass, "climate", "hottohStove CMG")

    stove.room_temp = 223
    assert await _wait(
        lambda: hass.states.get(entity_id).attributes["current_temperature"] == 22.3,
        timeout=3,
    )
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_set_half_degree(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """A setpoint of 20.5 °C is sent as 205 and shows up quickly."""
    await _setup(hass, config_entry)
    entity_id = _entity_id(hass, "climate", "hottohStove CMG")

    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": entity_id, "temperature": 20.5},
        blocking=True,
    )
    assert await _wait(lambda: ["3", "205"] in stove.writes, timeout=3)
    assert await _wait(lambda: stove.set_temp == 205)
    assert hass.states.get(entity_id).attributes["temperature"] == 20.5
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_number_and_legacy_service(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """Power level from the number entity (#7) and the legacy service."""
    await _setup(hass, config_entry)

    await hass.services.async_call(
        "number",
        "set_value",
        {
            "entity_id": _entity_id(hass, "number", "Stove CMG_set_power_level"),
            "value": 4,
        },
        blocking=True,
    )
    await hass.services.async_call(
        DOMAIN, "set_speed_fan_2", {"value": 1}, blocking=True
    )
    assert await _wait(
        lambda: ["2", "4"] in stove.writes and ["6", "1"] in stove.writes
    )
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_unload_releases_the_connection(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """Unloading closes the single connection of the module."""
    await _setup(hass, config_entry)
    assert stove.active == 1

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED
    assert await _wait(lambda: stove.active == 0, timeout=2)


async def test_setup_retry_when_unreachable(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """An unreachable stove makes the setup retry later."""
    stove.close()
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_optimistic_setpoint(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """The requested setpoint stays shown while the stove applies it."""
    stove.apply_delay = 1.5
    await _setup(hass, config_entry)
    entity_id = _entity_id(hass, "climate", "hottohStove CMG")

    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": entity_id, "temperature": 21.5},
        blocking=True,
    )
    assert hass.states.get(entity_id).attributes["temperature"] == 21.5

    # Another value changes before the stove applies the setpoint: the
    # slider must not jump back to the old setpoint.
    stove.room_temp = 230
    assert await _wait(
        lambda: hass.states.get(entity_id).attributes["current_temperature"] == 23.0
    )
    assert hass.states.get(entity_id).attributes["temperature"] == 21.5
    assert stove.set_temp == 200  # not applied yet

    assert await _wait(lambda: stove.set_temp == 215)
    await asyncio.sleep(0.5)
    assert hass.states.get(entity_id).attributes["temperature"] == 21.5
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_optimistic_switch(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """A switch shows its new state at once."""
    stove.apply_delay = 1.0
    await _setup(hass, config_entry)
    entity_id = _entity_id(hass, "switch", "Stove CMG_is_eco_mode")

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )
    assert hass.states.get(entity_id).state == "on"
    stove.room_temp = 230  # push before the stove applies the command
    await asyncio.sleep(0.5)
    assert hass.states.get(entity_id).state == "on"
    assert await _wait(lambda: stove.eco == "1")
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_optimistic_value_expires(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """If the stove does not apply the command, its value comes back."""
    stove.ignore_writes = True
    with patch("custom_components.hottoh.entity.OPTIMISTIC_TIMEOUT", 1):
        await _setup(hass, config_entry)
        entity_id = _entity_id(hass, "climate", "hottohStove CMG")
        await hass.services.async_call(
            "climate",
            "set_temperature",
            {"entity_id": entity_id, "temperature": 25},
            blocking=True,
        )
        assert hass.states.get(entity_id).attributes["temperature"] == 25
        assert await _wait(
            lambda: hass.states.get(entity_id).attributes["temperature"] == 20.0
        )
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_action_sensor_is_an_enum(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """The action sensor lists its states so they can be translated."""
    await _setup(hass, config_entry)
    state = hass.states.get(_entity_id(hass, "sensor", "Stove CMG_action"))
    assert state.attributes["device_class"] == "enum"
    assert "heating" in state.attributes["options"]
    assert state.state in state.attributes["options"]


@pytest.mark.parametrize(
    ("code", "expected", "raw_state"),
    [
        (53, "error_flame_stop", "error_flame_stop"),
        (54, "error_ignition_failed", "error_ignition_failed"),
        (50, "alarm", "50"),
        (99, "alarm", "99"),
        (150, "unknown", "150"),
    ],
)
async def test_action_sensor_raw_codes(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    stove: FakeStove,
    caplog: pytest.LogCaptureFixture,
    code: int,
    expected: str,
    raw_state: str,
) -> None:
    """Edilkamin alarm codes are mapped, other codes stay visible (#36)."""
    stove.state = code
    await _setup(hass, config_entry)
    state = hass.states.get(_entity_id(hass, "sensor", "Stove CMG_action"))
    assert state.state == expected
    assert state.attributes["raw_state"] == raw_state
    assert ("Unknown stove state" in caplog.text) == (raw_state.isdigit())
    assert await hass.config_entries.async_unload(config_entry.entry_id)


@pytest.mark.parametrize(
    ("code", "expected", "alarm_code"),
    [
        (8, "off", None),
        (15, "off", None),
        (49, "off", None),
        (50, "on", 50),
        (61, "on", 61),
        (99, "on", 99),
        (100, "off", None),
    ],
)
async def test_alarm_binary_sensor(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    stove: FakeStove,
    code: int,
    expected: str,
    alarm_code: int | None,
) -> None:
    """The alarm sensor covers named and unnamed codes and gives the code."""
    stove.state = code
    await _setup(hass, config_entry)
    state = hass.states.get(_entity_id(hass, "binary_sensor", "Stove CMG_alarm"))
    assert state.state == expected
    assert state.attributes["code"] == alarm_code
    assert state.attributes["device_class"] == "problem"
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_alarm_starts_and_clears(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """The alarm sensor follows the stove without a reload."""
    await _setup(hass, config_entry)
    entity_id = _entity_id(hass, "binary_sensor", "Stove CMG_alarm")
    assert hass.states.get(entity_id).state == "off"
    stove.state = 50
    assert await _wait(lambda: hass.states.get(entity_id).state == "on")
    assert hass.states.get(entity_id).attributes["code"] == 50
    stove.state = 0
    assert await _wait(lambda: hass.states.get(entity_id).state == "off")
    assert hass.states.get(entity_id).attributes["code"] is None
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_fan_auto_mode(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """The level above the maximum is AUTO, as in the mobile app."""
    await _setup(hass, config_entry)
    entity_id = _entity_id(hass, "climate", "hottohStove CMG")

    await hass.services.async_call(
        "climate",
        "set_fan_mode",
        {"entity_id": entity_id, "fan_mode": "auto"},
        blocking=True,
    )
    # The maximum of the fake stove is 5: AUTO is 6.
    assert await _wait(lambda: ["5", "6"] in stove.writes, timeout=3)
    assert await _wait(lambda: stove.fan1 == 6)
    assert await _wait(
        lambda: hass.states.get(entity_id).attributes["fan_mode"] == "auto"
    )

    await hass.services.async_call(
        "climate",
        "set_fan_mode",
        {"entity_id": entity_id, "fan_mode": "2"},
        blocking=True,
    )
    assert await _wait(lambda: ["5", "2"] in stove.writes, timeout=3)
    assert await _wait(lambda: hass.states.get(entity_id).attributes["fan_mode"] == "2")
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_diagnostics(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """Diagnostics expose the raw frames, without the host (#40)."""
    from custom_components.hottoh.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    await _setup(hass, config_entry)
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diag["entry"]["data"]["host"] == "**REDACTED**"
    assert diag["stove_name"] == "Stove CMG"
    assert diag["data_0"]["1"] == "9"
    assert diag["data_0"]["8"] == "0"  # chrono flag
    assert diag["info"]["1"] == "1.2.3"
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_remove_stale_device(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """A device left by an older stove name can be removed, not the current one (#40)."""
    from custom_components.hottoh import async_remove_config_entry_device
    from homeassistant.helpers import device_registry as dr

    await _setup(hass, config_entry)
    registry = dr.async_get(hass)
    (current,) = dr.async_entries_for_config_entry(registry, config_entry.entry_id)
    assert (DOMAIN, "Stove CMG") in current.identifiers
    stale = registry.async_get_or_create(
        config_entry_id=config_entry.entry_id, identifiers={(DOMAIN, "Stove 0")}
    )
    assert not await async_remove_config_entry_device(hass, config_entry, current)
    assert await async_remove_config_entry_device(hass, config_entry, stale)
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_fan_select_auto(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """The fan setting select offers "auto" (max + 1) besides the levels."""
    await _setup(hass, config_entry)
    entity_id = _entity_id(hass, "select", "Stove CMG_set_speed_fan_1")
    assert hass.states.get(entity_id).attributes["options"][-1] == "auto"

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": entity_id, "option": "auto"},
        blocking=True,
    )
    assert await _wait(lambda: ["5", "6"] in stove.writes, timeout=3)
    assert await _wait(lambda: stove.fan1 == 6)
    assert await _wait(lambda: hass.states.get(entity_id).state == "auto")

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": entity_id, "option": "4"},
        blocking=True,
    )
    assert await _wait(lambda: ["5", "4"] in stove.writes, timeout=3)
    assert await _wait(lambda: hass.states.get(entity_id).state == "4")
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_fan_number_migrated_to_select(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """The old fan setting number entities are replaced by selects."""
    config_entry.add_to_hass(hass)
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "number",
        DOMAIN,
        "Stove CMG_set_speed_fan_1",
        config_entry=config_entry,
        suggested_object_id="stove_cmg_fan_1_setting",
    )
    await _setup(hass, config_entry)
    assert registry.async_get(old.entity_id) is None
    assert not registry.async_get_entity_id(
        "number", DOMAIN, "Stove CMG_set_speed_fan_1"
    )
    assert (
        registry.async_get_entity_id("select", DOMAIN, "Stove CMG_set_speed_fan_1")
        == "select.stove_cmg_fan_1_setting"
    )
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_fan_speed_sensor_is_a_level(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """The fan speed is a step, and the one above the maximum is AUTO."""
    await _setup(hass, config_entry)
    entity_id = _entity_id(hass, "sensor", "Stove CMG_speed_fan_1")

    state = hass.states.get(entity_id)
    assert state.state == "3"
    assert "unit_of_measurement" not in state.attributes

    # The maximum of the fake stove is 5: AUTO is 6.
    stove.fan1_speed = 6
    assert await _wait(lambda: hass.states.get(entity_id).state == "auto")
    assert await hass.config_entries.async_unload(config_entry.entry_id)
