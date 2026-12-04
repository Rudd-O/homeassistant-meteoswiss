"""When one MeteoSwiss service fails, the data of the others is still shown."""

from __future__ import annotations

import logging
from datetime import timedelta

import aiohttp
import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.meteoswiss.const import DOMAIN

from .conftest import (
    CURRENT_CONDITION_URL,
    FORECAST_RE,
    RECORDED_AT,
    MeteoSwissAPI,
    fixture_bytes,
)
from .helpers import setup_entry

# The recorded measurements were taken at 09:20 UTC.
NEWER_MEASUREMENTS = fixture_bytes("VQHA80.csv").replace(
    b";202612030920;-0.20;", b";202612030930;1.50;"
)


async def _advance(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: int = 5
) -> None:
    for _ in range(minutes // 5):
        freezer.tick(timedelta(minutes=5))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)


def _state(hass: HomeAssistant, entity_id: str) -> str:
    return hass.states.get(entity_id).state


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.levelno >= logging.WARNING and r.name.startswith("custom_components")
    ]


async def test_measurements_go_on_without_forecast(
    hass: HomeAssistant,
    meteoswiss_api: MeteoSwissAPI,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    freezer.move_to(RECORDED_AT)
    await setup_entry(hass)
    caplog.set_level(logging.INFO)
    meteoswiss_api.replace(FORECAST_RE, status=503)
    meteoswiss_api.replace(CURRENT_CONDITION_URL, body=NEWER_MEASUREMENTS)
    await _advance(hass, freezer, 15)

    # New measurements are shown, the last forecast is kept.
    assert _state(hass, "sensor.grenchen_temperature") == "1.5"
    weather = hass.states.get("weather.solothurn")
    assert weather.state == "fog"
    assert weather.attributes["temperature"] == 1.5
    # One warning, not one per update.
    assert len(_warnings(caplog)) == 1, _warnings(caplog)
    assert "Cannot update the forecast" in _warnings(caplog)[0]

    meteoswiss_api.replace(
        FORECAST_RE,
        body=fixture_bytes("forecast_4500.json"),
        content_type="application/json",
    )
    await _advance(hass, freezer)
    assert "The forecast from MeteoSwiss is available again" in caplog.text


@pytest.mark.usefixtures("meteoswiss_api")
async def test_forecast_is_kept_three_hours(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: FrozenDateTimeFactory
) -> None:
    """An old forecast is not shown as current forever; no repair is raised."""
    freezer.move_to(RECORDED_AT)
    await setup_entry(hass)
    meteoswiss_api.replace(FORECAST_RE, status=503)
    await _advance(hass, freezer, 175)
    assert _state(hass, "weather.solothurn") == "fog"
    await _advance(hass, freezer, 10)
    assert _state(hass, "weather.solothurn") == "unavailable"
    # A download error is not a postal code without forecast.
    assert not [i for i in ir.async_get(hass).issues.values() if i.domain == DOMAIN]


async def test_forecast_goes_on_without_measurements(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(RECORDED_AT)
    await setup_entry(hass)
    meteoswiss_api.replace(
        CURRENT_CONDITION_URL, body=aiohttp.ClientConnectionError("down")
    )
    await _advance(hass, freezer, 5)
    # The last measurements are shown until they are too old.
    assert _state(hass, "sensor.grenchen_temperature") == "-0.2"
    assert _state(hass, "weather.solothurn") == "fog"
    await _advance(hass, freezer, 60)
    assert _state(hass, "sensor.grenchen_temperature") == "unavailable"
    assert _state(hass, "weather.solothurn") == "fog"
    # A download error is not a station without data.
    assert not [i for i in ir.async_get(hass).issues.values() if i.domain == DOMAIN]

    # It is 10:30 now; the service is back with a measurement of 10:30.
    meteoswiss_api.replace(
        CURRENT_CONDITION_URL,
        body=NEWER_MEASUREMENTS.replace(b";202612030930;", b";202612031030;"),
    )
    await _advance(hass, freezer)
    assert _state(hass, "sensor.grenchen_temperature") == "1.5"


async def test_setup_needs_both(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: FrozenDateTimeFactory
) -> None:
    """Without earlier data to keep, setup is retried until both work."""
    freezer.move_to(RECORDED_AT)
    meteoswiss_api.replace(FORECAST_RE, status=503)
    entry = await setup_entry(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY
