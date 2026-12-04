"""MeteoSwiss resources are downloaded once for all entries."""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import timedelta

import aiohttp
import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.meteoswiss.const import DOMAIN
from custom_components.meteoswiss.downloads import async_get_downloads

from .conftest import (
    CURRENT_CONDITION_URL,
    CURRENT_PRECIPITATION_URL,
    RECORDED_AT,
    STATION_URL,
    MeteoSwissAPI,
)
from .helpers import setup_entry

ZURICH = {
    "postcode": 8001,
    "forecast_name": "Zürich",
    "update_interval": 5,
    "station": "SMA",
    "real_time_name": "Fluntern",
}


def _downloads(api: MeteoSwissAPI) -> Counter[str]:
    return Counter(call.request.url.split("?")[0] for call in api.calls)


async def _next_update(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(timedelta(minutes=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_entries_share_the_measurements(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(RECORDED_AT)
    await setup_entry(hass)
    await setup_entry(hass, ZURICH, title="Zürich")
    assert hass.states.get("sensor.grenchen_temperature").state == "-0.2"
    assert hass.states.get("sensor.fluntern_temperature").state == "-0.6"
    downloads = _downloads(meteoswiss_api)
    # Both entries were set up within a minute: one download of each file.
    assert downloads[CURRENT_CONDITION_URL] == 1
    assert downloads[CURRENT_PRECIPITATION_URL] == 1

    meteoswiss_api.calls.clear()
    await _next_update(hass, freezer)
    downloads = _downloads(meteoswiss_api)
    assert downloads[CURRENT_CONDITION_URL] == 1
    assert downloads[CURRENT_PRECIPITATION_URL] == 1
    # Every postal code has its own forecast.
    forecasts = [url for url in downloads if "forecast" in url]
    assert sum(downloads[url] for url in forecasts) == 2


async def test_every_update_gets_new_data(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: FrozenDateTimeFactory
) -> None:
    """The shared data is never older than an update interval."""
    freezer.move_to(RECORDED_AT)
    await setup_entry(hass)
    for _ in range(3):
        meteoswiss_api.calls.clear()
        await _next_update(hass, freezer)
        assert _downloads(meteoswiss_api)[CURRENT_CONDITION_URL] == 1


async def test_concurrent_requests_download_once(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI
) -> None:
    downloads = async_get_downloads(hass)
    first, second = await asyncio.gather(
        downloads.measurement_rows(), downloads.measurement_rows()
    )
    assert first is second
    assert _downloads(meteoswiss_api)[CURRENT_CONDITION_URL] == 1


async def test_errors_are_not_kept(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI
) -> None:
    downloads = async_get_downloads(hass)
    meteoswiss_api.replace(
        CURRENT_CONDITION_URL, body=aiohttp.ClientConnectionError("down")
    )
    with pytest.raises(aiohttp.ClientConnectionError):
        await downloads.measurement_rows()
    meteoswiss_api.replace(CURRENT_CONDITION_URL, body=b"Station/Location;Date\n")
    weather_rows, _ = await downloads.measurement_rows()
    assert weather_rows == []


async def test_a_timed_out_caller_does_not_cancel_the_download(
    hass: HomeAssistant,
) -> None:
    """Entries share a download; one giving up does not cancel it for all."""
    downloads = async_get_downloads(hass)
    release = asyncio.Event()
    started = 0

    async def slow_rows() -> tuple[list[dict[str, str]], list[dict[str, str]]]:
        nonlocal started
        started += 1
        await release.wait()
        return [{"Station/Location": "GRE"}], []

    downloads.client.get_measurement_rows = slow_rows  # type: ignore[method-assign]
    impatient = asyncio.ensure_future(downloads.measurement_rows())
    patient = asyncio.ensure_future(downloads.measurement_rows())
    await asyncio.sleep(0)
    impatient.cancel()
    await asyncio.sleep(0)
    release.set()
    weather_rows, _ = await patient
    assert weather_rows == [{"Station/Location": "GRE"}]
    assert started == 1
    assert impatient.cancelled()


async def test_flows_share_the_station_list(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI
) -> None:
    for _ in range(2):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"latitude": 47.2088, "longitude": 7.5323}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"postcode": "4500", "forecast_name": "Solothurn", "update_interval": 5},
        )
        assert result["step_id"] == "user_three"
        hass.config_entries.flow.async_abort(result["flow_id"])
    assert _downloads(meteoswiss_api)[STATION_URL] == 1


async def test_station_list_is_renewed_daily(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: FrozenDateTimeFactory
) -> None:
    downloads = async_get_downloads(hass)
    await downloads.stations()
    freezer.tick(timedelta(hours=23))
    await downloads.stations()
    assert _downloads(meteoswiss_api)[STATION_URL] == 1
    freezer.tick(timedelta(hours=2))
    await downloads.stations()
    assert _downloads(meteoswiss_api)[STATION_URL] == 2
