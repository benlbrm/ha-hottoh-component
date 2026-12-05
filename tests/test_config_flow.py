"""Tests for the HottoH config flow."""

from __future__ import annotations

import socket

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hottoh.const import CONF_ECO_TEMP, DOMAIN
from homeassistant.config_entries import SOURCE_DHCP, SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

from .fake_stove import FakeStove


async def test_user_flow_releases_the_connection(
    hass: HomeAssistant, stove: FakeStove
) -> None:
    """The connection test must not keep the single connection (#30)."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "127.0.0.1", CONF_PORT: stove.port}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Stove CMG"
    assert result["data"][CONF_PORT] == stove.port
    assert result["data"][CONF_ECO_TEMP] == 18.0
    assert stove.connections >= 1
    await hass.async_block_till_done()
    # Setup opened its own connection: only one is open at a time.
    assert stove.active == 1
    assert stove.connections == 2


async def test_user_flow_cannot_connect(hass: HomeAssistant, socket_enabled) -> None:
    """An unreachable stove shows an error."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "127.0.0.1", CONF_PORT: port}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_already_configured(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """The same host cannot be added twice."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "127.0.0.1", CONF_PORT: stove.port}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_dhcp_discovery_prefills_host(hass: HomeAssistant) -> None:
    """A discovered module opens the form with its address."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=DhcpServiceInfo(
            ip="192.168.1.50", hostname="hottoh", macaddress="c49300aabbcc"
        ),
    )
    assert result["type"] is FlowResultType.FORM
    schema = result["data_schema"].schema
    host_key = next(key for key in schema if key == CONF_HOST)
    assert host_key.default() == "192.168.1.50"


async def test_options_flow_updates_presets(
    hass: HomeAssistant, config_entry: MockConfigEntry, stove: FakeStove
) -> None:
    """Options open on current HA (#24) and are applied after reload."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_HOST: "127.0.0.1",
            CONF_PORT: stove.port,
            "away_temp": 16.0,
            "comfort_temp": 21.0,
            CONF_ECO_TEMP: 19.5,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert config_entry.options[CONF_ECO_TEMP] == 19.5

    entity_id = _climate_entity_id(hass)
    await hass.services.async_call(
        "climate",
        "set_preset_mode",
        {"entity_id": entity_id, "preset_mode": "eco"},
        blocking=True,
    )
    assert await _wait(lambda: ["3", "195"] in stove.writes)
    assert await hass.config_entries.async_unload(config_entry.entry_id)


def _climate_entity_id(hass: HomeAssistant) -> str:
    return hass.states.async_entity_ids("climate")[0]


async def _wait(predicate, timeout: float = 5) -> bool:
    import asyncio

    for _ in range(int(timeout / 0.05)):
        if predicate():
            return True
        await asyncio.sleep(0.05)
    return False
