"""Tests for the weather entity."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.components.weather import (
    DOMAIN as WEATHER_DOMAIN,
)
from homeassistant.components.weather import (
    SERVICE_GET_FORECASTS,
)
from homeassistant.core import HomeAssistant

from .conftest import LOCATIONS, RECORDED_AT
from .helpers import setup_entry

pytestmark = pytest.mark.usefixtures("meteoswiss_api")


async def _forecast(hass: HomeAssistant, entity_id: str, kind: str) -> list[Any]:
    response = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": entity_id, "type": kind},
        blocking=True,
        return_response=True,
    )
    return response[entity_id]["forecast"]  # type: ignore[index]


@pytest.mark.parametrize("location", sorted(LOCATIONS))
async def test_weather_entity(
    hass: HomeAssistant, freezer: object, location: str
) -> None:
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    plz, _, _, station, rain = LOCATIONS[location]
    await setup_entry(
        hass,
        {
            "postcode": plz,
            "forecast_name": "Home",
            "update_interval": 5,
            "station": station,
            "real_time_name": "Station",
            "precipitation_station": rain,
            "real_time_precipitation_name": "Rain",
        },
        title=location,
    )
    state = hass.states.get("weather.home")
    assert state is not None
    assert state.state not in ("unavailable", "unknown")
    assert isinstance(state.attributes["temperature"], float)
    assert "postal code %s" % plz in state.attributes["attribution"]

    daily = await _forecast(hass, "weather.home", "daily")
    assert len(daily) >= 5
    assert daily[0]["datetime"].startswith("2026-12-03")
    assert {"temperature", "templow", "condition", "precipitation"} <= set(daily[0])

    hourly = await _forecast(hass, "weather.home", "hourly")
    assert len(hourly) > 24
    # The first entry is the hour in progress.
    assert hourly[0]["datetime"] == "2026-12-03T09:00:00Z"
    assert hourly[1]["datetime"] == "2026-12-03T10:00:00Z"


async def test_current_values(hass: HomeAssistant, freezer: object) -> None:
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    await setup_entry(hass)
    attributes = hass.states.get("weather.solothurn").attributes
    # Grenchen (GRE) measurements from the recorded VQHA80.csv.
    assert attributes["temperature"] == -0.2
    assert attributes["humidity"] == 99
    assert attributes["pressure"] == 984.1
    assert attributes["wind_speed"] == 4.3
    assert attributes["wind_bearing"] == 24.0
