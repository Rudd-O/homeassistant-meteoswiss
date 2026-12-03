"""Tests for the setup flow."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.meteoswiss.const import DOMAIN

from .conftest import LOCATIONS
from .helpers import assert_errors_translated

pytestmark = pytest.mark.usefixtures("meteoswiss_api")


async def _start(hass: HomeAssistant, lat: float, lon: float) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"latitude": lat, "longitude": lon}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user_two"
    return result


def _default(result: dict[str, Any], key: str) -> Any:
    for field in result["data_schema"].schema:
        if field == key:
            return field.default()
    raise KeyError(key)


async def test_full_flow(hass: HomeAssistant) -> None:
    result = await _start(hass, 47.2088, 7.5323)
    # Postal code guessed from OpenStreetMap.
    assert _default(result, "postcode") == "4500"
    assert _default(result, "update_interval") == 5

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "4500", "forecast_name": "Solothurn", "update_interval": 5},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user_three"
    # Closest stations are preselected.
    assert _default(result, "station") == "Grenchen (GRE)"
    assert _default(result, "real_time_name") == "Grenchen"
    assert _default(result, "precipitation_station") == "Riedholz / Wallierhof (WHF)"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "station": "Grenchen (GRE)",
            "real_time_name": "Grenchen",
            "precipitation_station": "Riedholz / Wallierhof (WHF)",
            "real_time_precipitation_name": "Riedholz",
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Solothurn / Grenchen / Riedholz"
    assert result["data"] == {
        "postcode": 4500,
        "forecast_name": "Solothurn",
        "update_interval": 5,
        "station": "GRE",
        "real_time_name": "Grenchen",
        "precipitation_station": "WHF",
        "real_time_precipitation_name": "Riedholz",
    }
    assert hass.states.get("sensor.grenchen_temperature") is not None


@pytest.mark.parametrize("location", sorted(LOCATIONS))
async def test_closest_stations_are_proposed(
    hass: HomeAssistant, location: str
) -> None:
    plz, lat, lon, station, rain = LOCATIONS[location]
    result = await _start(hass, lat, lon)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": str(plz), "forecast_name": location, "update_interval": 5},
    )
    assert result["step_id"] == "user_three"
    assert _default(result, "station").endswith(f"({station})")
    assert _default(result, "precipitation_station").endswith(f"({rain})")


async def test_invalid_postcode(hass: HomeAssistant) -> None:
    result = await _start(hass, 47.2088, 7.5323)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "45000", "forecast_name": "Solothurn", "update_interval": 5},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"postcode": "invalid_postcode"}
    assert_errors_translated(result)


async def test_update_interval_too_low(hass: HomeAssistant) -> None:
    result = await _start(hass, 47.2088, 7.5323)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "4500", "forecast_name": "Solothurn", "update_interval": 0},
    )
    assert result["errors"] == {"update_interval": "update_interval_too_low"}
    assert_errors_translated(result)


@pytest.mark.parametrize(
    ("latitude", "longitude", "errors"),
    [
        (91.0, 7.5, {"latitude": "lat"}),
        (47.2, -181.0, {"longitude": "lon"}),
        (-91.0, 181.0, {"latitude": "lat", "longitude": "lon"}),
    ],
)
async def test_invalid_position(
    hass: HomeAssistant, latitude: float, longitude: float, errors: dict[str, str]
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"latitude": latitude, "longitude": longitude}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == errors
    assert_errors_translated(result)


async def test_empty_forecast_name(hass: HomeAssistant) -> None:
    result = await _start(hass, 47.2088, 7.5323)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "4500", "forecast_name": "  ", "update_interval": 5},
    )
    assert result["errors"] == {"forecast_name": "forecast_name_empty"}
    assert_errors_translated(result)
