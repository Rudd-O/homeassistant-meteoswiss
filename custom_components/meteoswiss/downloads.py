"""Downloads from MeteoSwiss, shared by all config entries.

The measurements of all stations come in the same two files, so entries
that update at the same time download them once.  The station list
changes rarely and is kept for a day.  Errors are never kept: the next
request tries again.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any, cast

from hamsclientfork import AsyncMeteoSwissClient, StationType
from hamsclientfork.client import Station, closest_station, filter_stations
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

DATA_DOWNLOADS: HassKey[SharedDownloads] = HassKey(f"{DOMAIN}_downloads")

# Shorter than the shortest update interval, so every update of an entry
# gets fresh data, but long enough for entries updating together.
DATA_TTL = timedelta(seconds=60)
STATIONS_TTL = timedelta(days=1)
# The detailed forecast is only downloaded for hourly forecasts, which the
# frontend asks for at every update; its symbols cover three hours each.
PLZ_DETAIL_TTL = timedelta(minutes=30)

type Rows = tuple[list[dict[str, str]], list[dict[str, str]]]


def async_get_downloads(hass: HomeAssistant) -> SharedDownloads:
    """Return the downloads shared by the entries of this Home Assistant."""
    if (downloads := hass.data.get(DATA_DOWNLOADS)) is None:
        downloads = hass.data[DATA_DOWNLOADS] = SharedDownloads(hass)
    return downloads


class SharedDownloads:
    """Download each MeteoSwiss resource once for all entries."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self.client = AsyncMeteoSwissClient(async_get_clientsession(hass))
        self._cache: dict[str, tuple[datetime, Any]] = {}
        self._pending: dict[str, asyncio.Task[Any]] = {}

    async def _get(
        self, key: str, fetch: Callable[[], Awaitable[Any]], ttl: timedelta
    ) -> Any:
        cached = self._cache.get(key)
        if cached is not None and dt_util.utcnow() - cached[0] < ttl:
            return cached[1]
        if (task := self._pending.get(key)) is None:
            task = self._hass.async_create_background_task(
                self._fetch(key, fetch), f"{DOMAIN} download {key}"
            )
            # Read the error if every caller gave up waiting for the task.
            task.add_done_callback(lambda t: t.cancelled() or t.exception())
            # The task starts eagerly and may already be done.
            if not task.done():
                self._pending[key] = task
        # A caller that times out does not cancel the download of the others.
        return await asyncio.shield(task)

    async def _fetch(self, key: str, fetch: Callable[[], Awaitable[Any]]) -> Any:
        try:
            value = await fetch()
        finally:
            self._pending.pop(key, None)
        self._cache[key] = (dt_util.utcnow(), value)
        _LOGGER.debug("Downloaded %s", key)
        return value

    async def _download_stations(self) -> dict[str, Station]:
        # A client keeps its station list forever; take a new one each day.
        client = AsyncMeteoSwissClient(async_get_clientsession(self._hass))
        return await client.get_all_stations()

    async def forecast(self, postcode: int) -> dict[str, Any]:
        """Return the raw forecast of a postal code."""
        return cast(
            dict[str, Any],
            await self._get(
                f"forecast {postcode}",
                lambda: self.client.get_forecast(postcode),
                DATA_TTL,
            ),
        )

    async def plz_detail(self, postcode: int) -> dict[str, Any]:
        """Return the raw detailed forecast of a postal code."""
        return cast(
            dict[str, Any],
            await self._get(
                f"detailed forecast {postcode}",
                lambda: self.client.get_plz_detail(postcode),
                PLZ_DETAIL_TTL,
            ),
        )

    async def measurement_rows(self) -> Rows:
        """Return the rows of the weather and the precipitation network."""
        return cast(
            Rows,
            await self._get("measurements", self.client.get_measurement_rows, DATA_TTL),
        )

    async def stations(
        self, station_type: StationType | None = None
    ) -> dict[str, Station]:
        """Return the automatic stations, optionally only those of a type."""
        stations = cast(
            dict[str, Station],
            await self._get("stations", self._download_stations, STATIONS_TTL),
        )
        return filter_stations(stations, station_type)

    async def closest_station(
        self, lat: float, lon: float, station_type: StationType
    ) -> str | None:
        """Return the code of the station of a type closest to a position."""
        return closest_station(await self.stations(station_type), lat, lon)

    async def station_name(self, code: str) -> str | None:
        """Return the name of a station, or None if it does not exist."""
        station = (await self.stations()).get(code)
        return station["name"] if station else None
