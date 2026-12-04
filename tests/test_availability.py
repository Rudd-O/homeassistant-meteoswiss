"""Entities follow the availability of the MeteoSwiss service."""

from __future__ import annotations

import logging
from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .conftest import (
    CURRENT_CONDITION_URL,
    CURRENT_PRECIPITATION_URL,
    FORECAST_RE,
    RECORDED_AT,
    MeteoSwissAPI,
    fixture_bytes,
)
from .helpers import setup_entry

ENTITIES = ("weather.solothurn", "sensor.grenchen_temperature")


async def _next_update(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(timedelta(minutes=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def _break(api: MeteoSwissAPI) -> None:
    """MeteoSwiss is down: neither forecast nor measurements."""
    for url in (FORECAST_RE, CURRENT_CONDITION_URL, CURRENT_PRECIPITATION_URL):
        api.replace(url, status=503)


def _repair(api: MeteoSwissAPI) -> None:
    api.replace(
        FORECAST_RE,
        body=fixture_bytes("forecast_4500.json"),
        content_type="application/json",
    )
    api.replace(CURRENT_CONDITION_URL, body=fixture_bytes("VQHA80.csv"))
    api.replace(CURRENT_PRECIPITATION_URL, body=fixture_bytes("VQHA98.csv"))


async def test_entities_unavailable_while_service_is_down(
    hass: HomeAssistant,
    meteoswiss_api: MeteoSwissAPI,
    freezer: FrozenDateTimeFactory,
) -> None:
    freezer.move_to(RECORDED_AT)
    await setup_entry(hass)
    for entity_id in ENTITIES:
        assert hass.states.get(entity_id).state != "unavailable"

    _break(meteoswiss_api)
    await _next_update(hass, freezer)
    for entity_id in ENTITIES:
        assert hass.states.get(entity_id).state == "unavailable", entity_id

    _repair(meteoswiss_api)
    await _next_update(hass, freezer)
    assert hass.states.get("weather.solothurn").state == "fog"
    assert hass.states.get("sensor.grenchen_temperature").state == "-0.2"


async def test_outage_is_logged_once(
    hass: HomeAssistant,
    meteoswiss_api: MeteoSwissAPI,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    freezer.move_to(RECORDED_AT)
    await setup_entry(hass)
    caplog.clear()
    caplog.set_level(logging.INFO)

    _break(meteoswiss_api)
    for _ in range(3):
        await _next_update(hass, freezer)
    problems = [
        r
        for r in caplog.records
        if r.levelno >= logging.WARNING and r.name.startswith("custom_components")
    ]
    assert len(problems) == 1, [r.getMessage() for r in problems]
    assert problems[0].exc_info is None  # no traceback for a network error

    _repair(meteoswiss_api)
    await _next_update(hass, freezer)
    assert any(
        "recovered" in r.getMessage()
        for r in caplog.records
        if r.name.startswith("custom_components")
    )
