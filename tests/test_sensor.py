"""Tests for the real-time sensors."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .conftest import LOCATIONS, RECORDED_AT, STATION_URL, MeteoSwissAPI
from .helpers import setup_entry

pytestmark = pytest.mark.usefixtures("meteoswiss_api")

# Values of the recorded VQHA80.csv at 2026-12-03 09:20 UTC.
GRENCHEN = {
    "temperature": "-0.2",
    "10_minute_rain": "0.0",
    "10_minute_sun": "0.0",
    "sun_irradiation": "51.0",
    "humidity": "99.2",
    "dew_point": "-0.3",
    "wind_direction": "24.0",
    "wind_speed": "4.3",
    "wind_speed_max": "6.8",
    "pressure": "984.1",
    "pressure_qff": "1038.0",
    "pressure_qnh": "1035.5",
}


async def test_weather_station_values(hass: HomeAssistant, freezer: object) -> None:
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    await setup_entry(hass)
    for key, value in GRENCHEN.items():
        state = hass.states.get(f"sensor.grenchen_{key}")
        assert state is not None, key
        assert state.state == value, key


async def test_missing_measurement_is_unavailable(
    hass: HomeAssistant, freezer: object
) -> None:
    """Ulrichen does not report QFF pressure ('-' in the data)."""
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    plz, _, _, station, _ = LOCATIONS["Ulrichen"]
    await setup_entry(
        hass,
        {
            "postcode": plz,
            "forecast_name": "Ulrichen",
            "update_interval": 5,
            "station": station,
            "real_time_name": "Ulrichen",
        },
        title="Ulrichen",
    )
    assert hass.states.get("sensor.ulrichen_pressure_qff").state == "unavailable"
    assert hass.states.get("sensor.ulrichen_pressure_qnh").state == "1032.1"
    assert hass.states.get("sensor.ulrichen_temperature").state == "-10.6"


async def test_precipitation_station(hass: HomeAssistant, freezer: object) -> None:
    """A precipitation station only reports rain."""
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    await setup_entry(
        hass,
        {
            "postcode": 2540,
            "forecast_name": "Grenchen",
            "update_interval": 5,
            "precipitation_station": "AGSTE",
            "real_time_precipitation_name": "Aarberg",
        },
        title="Grenchen",
    )
    assert hass.states.get("sensor.aarberg_10_minute_rain").state == "0.0"
    # It measures nothing else: those sensors are disabled.
    entity = er.async_get(hass).async_get("sensor.aarberg_temperature")
    assert entity.disabled_by is er.RegistryEntryDisabler.INTEGRATION


AARBERG = {
    "postcode": 2540,
    "forecast_name": "Grenchen",
    "update_interval": 5,
    "precipitation_station": "AGSTE",
    "real_time_precipitation_name": "Aarberg",
}


async def test_all_enabled_without_station_list(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: object
) -> None:
    """If the station type cannot be looked up, nothing is disabled."""
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    meteoswiss_api.replace(STATION_URL, status=503)
    await setup_entry(hass, AARBERG, title="Grenchen")
    entity = er.async_get(hass).async_get("sensor.aarberg_temperature")
    assert entity.disabled_by is None


async def test_weather_station_as_precipitation_station(
    hass: HomeAssistant, freezer: object
) -> None:
    """Older versions allowed weather stations here; they measure everything."""
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    await setup_entry(
        hass,
        {**AARBERG, "precipitation_station": "GRE"},
        title="Grenchen",
    )
    assert hass.states.get("sensor.aarberg_temperature").state == "-0.2"
