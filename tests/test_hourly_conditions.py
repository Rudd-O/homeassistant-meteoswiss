"""Hourly forecasts carry the condition of the detailed forecast."""

from __future__ import annotations

import datetime
from collections import Counter
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.weather import DOMAIN as WEATHER_DOMAIN
from homeassistant.components.weather import SERVICE_GET_FORECASTS
from homeassistant.core import HomeAssistant

from .conftest import FORECAST_RE, PLZ_DETAIL_RE, MeteoSwissAPI, fixture_bytes
from .helpers import setup_entry

# The detailed forecast was recorded ten minutes after this forecast.
RECORDED = "2026-12-04T07:56:00+00:00"


async def _hourly(hass: HomeAssistant) -> list[dict[str, Any]]:
    response = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": "weather.solothurn", "type": "hourly"},
        blocking=True,
        return_response=True,
    )
    return response["weather.solothurn"]["forecast"]  # type: ignore[index,no-any-return]


@pytest.fixture
def recorded_forecast(meteoswiss_api: MeteoSwissAPI) -> MeteoSwissAPI:
    meteoswiss_api.replace(
        FORECAST_RE,
        body=fixture_bytes("forecast_4500_simultaneous.json"),
        content_type="application/json",
    )
    return meteoswiss_api


def _local_hour(entry: dict[str, Any]) -> int:
    time = datetime.datetime.fromisoformat(entry["datetime"].replace("Z", "+00:00"))
    return (time + datetime.timedelta(hours=1)).hour  # CET


async def test_hourly_forecast_has_conditions(
    hass: HomeAssistant,
    recorded_forecast: MeteoSwissAPI,
    freezer: FrozenDateTimeFactory,
) -> None:
    freezer.move_to(RECORDED)
    await setup_entry(hass)
    hourly = await _hourly(hass)
    # The detailed forecast covers eight days from midnight; the forecast
    # one more, which has no condition.
    with_condition = [h for h in hourly if h.get("condition")]
    assert len(with_condition) >= 7 * 24
    assert all("precipitation_probability" in h for h in with_condition)
    # The hour in progress (08:00 local) has the symbol of 06:00 to 09:00.
    assert hourly[0]["datetime"] == "2026-12-04T07:00:00Z"
    assert hourly[0]["condition"] == "cloudy"  # symbol 135
    # Clear nights are only reported at night.
    clear_night = Counter(
        _local_hour(h) for h in hourly if h.get("condition") == "clear-night"
    )
    assert clear_night and all(hour >= 18 or hour < 9 for hour in clear_night)


async def test_detailed_forecast_downloaded_once(
    hass: HomeAssistant,
    recorded_forecast: MeteoSwissAPI,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The frontend asks for hourly forecasts at every update; one download."""
    freezer.move_to(RECORDED)
    await setup_entry(hass)
    for _ in range(3):
        await _hourly(hass)
    detail_calls = [
        c for c in recorded_forecast.calls if PLZ_DETAIL_RE.match(c.request.url)
    ]
    assert len(detail_calls) == 1
    freezer.tick(datetime.timedelta(minutes=31))
    await _hourly(hass)
    detail_calls = [
        c for c in recorded_forecast.calls if PLZ_DETAIL_RE.match(c.request.url)
    ]
    assert len(detail_calls) == 2


async def test_hourly_forecast_without_detailed_forecast(
    hass: HomeAssistant,
    recorded_forecast: MeteoSwissAPI,
    freezer: FrozenDateTimeFactory,
) -> None:
    """If the detailed forecast fails, the hourly forecast has no condition."""
    freezer.move_to(RECORDED)
    recorded_forecast.replace(PLZ_DETAIL_RE, status=503)
    await setup_entry(hass)
    hourly = await _hourly(hass)
    assert hourly
    assert not any("condition" in h for h in hourly)
    assert hass.states.get("weather.solothurn").state not in ("unavailable", "unknown")
