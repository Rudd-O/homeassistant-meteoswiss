"""Entities follow the availability of the MeteoSwiss service."""

from __future__ import annotations

from datetime import timedelta

import responses
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .conftest import FORECAST_RE, RECORDED_AT, fixture_bytes
from .helpers import setup_entry

ENTITIES = ("weather.solothurn", "sensor.grenchen_temperature")


async def _next_update(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(timedelta(minutes=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def _break(api: responses.RequestsMock) -> None:
    api.replace(responses.GET, FORECAST_RE, status=503)


def _repair(api: responses.RequestsMock) -> None:
    api.replace(
        responses.GET,
        FORECAST_RE,
        body=fixture_bytes("forecast_4500.json"),
        content_type="application/json",
    )


async def test_entities_unavailable_while_service_is_down(
    hass: HomeAssistant,
    meteoswiss_api: responses.RequestsMock,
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
