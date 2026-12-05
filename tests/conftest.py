"""Fixtures for HottoH tests."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hottoh.const import (
    CONF_AWAY_TEMP,
    CONF_COMFORT_TEMP,
    CONF_ECO_TEMP,
    DOMAIN,
)
from homeassistant.const import CONF_HOST, CONF_PORT

from .fake_stove import FakeStove

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load the integration from custom_components."""
    return


@pytest.fixture(autouse=True)
def fast_timeouts() -> Generator[None]:
    """Do not wait 20 s for an unreachable stove."""
    with patch("custom_components.hottoh.coordinator.CONNECT_TIMEOUT", 2):
        yield


@pytest.fixture
def stove(socket_enabled) -> Generator[FakeStove]:
    """A fake wifi module listening on localhost."""
    fake = FakeStove()
    yield fake
    fake.close()


@pytest.fixture
def config_entry(stove: FakeStove) -> MockConfigEntry:
    """A config entry pointing to the fake stove."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Stove CMG",
        data={
            CONF_HOST: "127.0.0.1",
            CONF_PORT: stove.port,
            CONF_AWAY_TEMP: 15.0,
            CONF_COMFORT_TEMP: 20.0,
            CONF_ECO_TEMP: 18.0,
        },
    )
