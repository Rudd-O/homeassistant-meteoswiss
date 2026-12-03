"""Diagnostics of MeteoSwiss config entries."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import (
    CONF_FORECAST_NAME,
    CONF_POSTCODE,
    CONF_REAL_TIME_NAME,
    CONF_REAL_TIME_PRECIPITATION_NAME,
)
from .coordinator import MeteoSwissConfigEntry

# The postal code and the names users give may tell where they live.  The
# station codes stay: stations are public and needed to reproduce problems.
TO_REDACT = {
    CONF_POSTCODE,
    CONF_FORECAST_NAME,
    CONF_REAL_TIME_NAME,
    CONF_REAL_TIME_PRECIPITATION_NAME,
    "name",
    "plz",
    "title",
    "unique_id",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MeteoSwissConfigEntry
) -> dict[str, Any]:
    """Return the settings, the update state and the last data of an entry."""
    coordinator = entry.runtime_data
    return {
        "entry": async_redact_data(
            {
                "title": entry.title,
                "unique_id": entry.unique_id,
                "version": entry.version,
                "minor_version": entry.minor_version,
                "data": dict(entry.data),
                "options": dict(entry.options),
            },
            TO_REDACT,
        ),
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "last_exception": repr(coordinator.last_exception)
            if coordinator.last_exception
            else None,
            "update_interval": str(coordinator.update_interval),
            # Time (Unix) since a station or the forecast has had no data.
            "no_data_since": dict(coordinator.first_error),
            "issue_raised": dict(coordinator.error_raised),
        },
        "data": async_redact_data(coordinator.data, TO_REDACT),
    }
