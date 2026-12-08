"""Diagnostics of the HottoH integration: the raw frames of the stove."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .coordinator import HottohConfigEntry

TO_REDACT = {CONF_HOST}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: HottohConfigEntry
) -> dict[str, Any]:
    """Return the raw INF / DAT 0 / DAT 2 frames, indexed like hottohpy reads them."""
    api = entry.runtime_data.api
    client = api.client

    def _frame(fields: list[str] | None) -> dict[str, str] | None:
        if fields is None:
            return None
        return {str(index): value for index, value in enumerate(fields)}

    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "stove_name": entry.runtime_data.stove_name,
        "connected": api.is_connected(),
        "info": _frame(client._info),
        "data_0": _frame(client._data),
        "data_2": _frame(client._data2),
    }
