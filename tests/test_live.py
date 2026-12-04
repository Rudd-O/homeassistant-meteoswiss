"""End-to-end tests against the real MeteoSwiss services (run with --live)."""

from __future__ import annotations

import asyncio
import socket
from collections.abc import AsyncGenerator
from unittest.mock import patch

import pytest
import pytest_socket
from aiohttp import ThreadedResolver
from homeassistant import config_entries
from homeassistant.components.weather import (
    DOMAIN as WEATHER_DOMAIN,
)
from homeassistant.components.weather import (
    SERVICE_GET_FORECASTS,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component import plugins

from custom_components.meteoswiss.const import DOMAIN

from .conftest import LOCATIONS

pytestmark = [
    pytest.mark.live,
    pytest.mark.usefixtures("socket_enabled", "real_resolver"),
]


@pytest.fixture
async def real_resolver(monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[None]:
    """Resolve host names for the real aiohttp session of Home Assistant.

    The test plugin blocks DNS and connections to other hosts than localhost,
    and shares one resolver across the event loops of all tests.
    """
    monkeypatch.setattr(socket, "getaddrinfo", plugins._real_getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", pytest_socket._true_connect)
    resolver = ThreadedResolver()
    resolver.real_close = resolver.close  # type: ignore[attr-defined]
    with patch(
        "homeassistant.helpers.aiohttp_client._async_make_resolver",
        return_value=resolver,
    ):
        yield


@pytest.mark.parametrize("location", sorted(LOCATIONS))
async def test_setup_flow_and_entities(hass: HomeAssistant, location: str) -> None:
    plz, lat, lon, _, _ = LOCATIONS[location]
    await asyncio.sleep(1.1)  # Nominatim allows one request per second.
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"latitude": lat, "longitude": lon}
    )
    assert result["step_id"] == "user_two"
    assert not result["errors"], result["errors"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": str(plz), "forecast_name": "Live", "update_interval": 5},
    )
    assert result["step_id"] == "user_three"
    defaults = {str(field): field.default() for field in result["data_schema"].schema}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "station": defaults["station"],
            "real_time_name": "Live station",
            "precipitation_station": defaults["precipitation_station"],
            "real_time_precipitation_name": "Live rain",
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = hass.config_entries.async_get_entry(result["result"].entry_id)
    assert entry is not None and entry.state is ConfigEntryState.LOADED

    state = hass.states.get("weather.live")
    assert state is not None
    assert state.state not in ("unavailable", "unknown"), state
    temperature = hass.states.get("sensor.live_station_temperature")
    assert temperature is not None
    assert float(temperature.state) == pytest.approx(0, abs=50)

    response = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": "weather.live", "type": "daily"},
        blocking=True,
        return_response=True,
    )
    assert len(response["weather.live"]["forecast"]) >= 5  # type: ignore[index,arg-type]
    response = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": "weather.live", "type": "hourly"},
        blocking=True,
        return_response=True,
    )
    hourly = response["weather.live"]["forecast"]  # type: ignore[index]
    assert sum(1 for h in hourly if h.get("condition")) >= 6 * 24  # type: ignore[union-attr]
