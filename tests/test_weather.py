"""Tests for the weather entity."""

from __future__ import annotations

import json
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.weather import (
    DOMAIN as WEATHER_DOMAIN,
)
from homeassistant.components.weather import (
    SERVICE_GET_FORECASTS,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import async_get_platforms

from custom_components.meteoswiss.const import DOMAIN
from custom_components.meteoswiss.downloads import DATA_DOWNLOADS

from .conftest import FORECAST_RE, LOCATIONS, RECORDED_AT, MeteoSwissAPI, fixture_bytes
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


def _forecast_with_icon(icon: int | None) -> bytes:
    data = json.loads(fixture_bytes("forecast_4500.json"))
    data["currentWeather"]["icon"] = icon
    data["currentWeather"]["iconV2"] = icon
    return json.dumps(data).encode()


async def test_unknown_condition_code(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: object
) -> None:
    """An icon code missing from the mapping is an unknown condition."""
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    meteoswiss_api.replace(
        FORECAST_RE,
        body=_forecast_with_icon(999),
        content_type="application/json",
    )
    await setup_entry(hass)
    state = hass.states.get("weather.solothurn")
    # The entity works (forecast and measurements are there) ...
    assert state.attributes["temperature"] == -0.2
    # ... only the current condition is not known.
    assert state.state == "unknown"


@pytest.mark.parametrize(("icon", "condition"), [(1, "sunny"), (101, "clear-night")])
async def test_condition_codes(
    hass: HomeAssistant,
    meteoswiss_api: MeteoSwissAPI,
    freezer: object,
    icon: int,
    condition: str,
) -> None:
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    meteoswiss_api.replace(
        FORECAST_RE,
        body=_forecast_with_icon(icon),
        content_type="application/json",
    )
    await setup_entry(hass)
    assert hass.states.get("weather.solothurn").state == condition


async def test_hourly_forecast_before_first_hour(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """When all forecast hours are ahead, the whole forecast is returned."""
    freezer.move_to("2026-12-02T20:00:00+00:00")  # data starts 23:00 UTC
    await setup_entry(hass)
    hourly = await _forecast(hass, "weather.solothurn", "hourly")
    assert hourly[0]["datetime"] == "2026-12-02T23:00:00Z"
    assert len(hourly) > 24


async def test_hourly_forecast_after_last_hour(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """When the data is outdated, the hourly forecast is empty, not an error."""
    freezer.move_to(RECORDED_AT)
    await setup_entry(hass)
    freezer.move_to("2026-12-30T00:00:00+00:00")
    assert await _forecast(hass, "weather.solothurn", "hourly") == []


async def test_invalid_legacy_icon_uses_icon_v2(
    hass: HomeAssistant,
    meteoswiss_api: MeteoSwissAPI,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """MeteoSwiss sends 32767 as legacy icon at times; iconV2 is then used."""
    freezer.move_to(RECORDED_AT)
    data = json.loads(fixture_bytes("forecast_4500.json"))
    data["currentWeather"]["icon"] = 32767
    data["currentWeather"]["iconV2"] = 1
    meteoswiss_api.replace(
        FORECAST_RE,
        body=json.dumps(data).encode(),
        content_type="application/json",
    )
    entry = await setup_entry(hass)
    assert hass.states.get("weather.solothurn").state == "sunny"
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("weather.solothurn").state == "sunny"
    warnings = [r for r in caplog.records if "invalid legacy" in r.getMessage()]
    assert len(warnings) == 1, "the warning is logged once, not at every update"


async def test_no_forecast_for_postcode(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Without forecast the entity is unavailable and has no forecasts."""
    freezer.move_to(RECORDED_AT)
    await setup_entry(
        hass, {"postcode": 1000, "forecast_name": "Nowhere", "update_interval": 5}
    )
    assert hass.states.get("weather.nowhere").state == "unavailable"
    # Services do not reach unavailable entities; ask the entity itself.
    (platform,) = [
        p for p in async_get_platforms(hass, DOMAIN) if p.domain == WEATHER_DOMAIN
    ]
    entity = platform.entities["weather.nowhere"]
    assert await entity.async_forecast_hourly() == []
    assert await entity.async_forecast_daily() == []


async def _weather_as_shown(hass: HomeAssistant) -> dict[str, Any]:
    state = hass.states.get("weather.solothurn")
    return {
        "state": state.state,
        "attributes": dict(state.attributes),
        "daily": await _forecast(hass, "weather.solothurn", "daily"),
        "hourly": await _forecast(hass, "weather.solothurn", "hourly"),
    }


async def test_forecast_answered_with_xml(
    hass: HomeAssistant,
    meteoswiss_api: MeteoSwissAPI,
    freezer: FrozenDateTimeFactory,
) -> None:
    """MeteoSwiss answers some requests with XML; the weather is the same.

    The XML and JSON answers were recorded at the same time.
    """
    freezer.move_to("2026-12-04T07:45:00+00:00")
    shown = {}
    for content_type, name in (
        ("application/json", "forecast_4500_simultaneous.json"),
        ("application/xhtml+xml", "forecast_4500_simultaneous.xml"),
    ):
        meteoswiss_api.replace(
            FORECAST_RE, body=fixture_bytes(name), content_type=content_type
        )
        entry = await setup_entry(hass)
        shown[content_type] = await _weather_as_shown(hass)
        assert await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()
        hass.data.pop(DATA_DOWNLOADS)  # download again for the next answer
    from_json, from_xml = shown.values()
    assert from_json["state"] not in ("unavailable", "unknown")
    assert len(from_json["daily"]) == 8
    assert from_xml == from_json
