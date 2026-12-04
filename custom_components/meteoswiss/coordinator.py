"""Data update coordinator of MeteoSwiss."""

import asyncio
import datetime
import logging
from collections.abc import Awaitable
from typing import TypeVar, cast

from hamsclientfork.aio import parse_conditions, parse_forecast
from hamsclientfork.client import (
    REQUEST_TIMEOUT,
    ClientResult,
    CurrentCondition,
    Forecast,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.issue_registry import IssueSeverity
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)
from homeassistant.util import dt as dt_util

from .const import (
    CONF_FORECAST_NAME,
    CONF_POSTCODE,
    CONF_PRECIPITATION_STATION,
    CONF_REAL_TIME_NAME,
    CONF_REAL_TIME_PRECIPITATION_NAME,
    CONF_STATION,
    DEFAULT_MAX_AGE,
    DOMAIN,
)
from .downloads import async_get_downloads

_LOGGER = logging.getLogger(__package__)
_T = TypeVar("_T")
MAX_CONTINUOUS_ERROR_TIME = datetime.timedelta(hours=1)
# The library gives each request REQUEST_TIMEOUT seconds; the forecast may
# take two requests in a row (the second bypasses a stale cache).  Leave
# them the time, plus some for reading the answers.
UPDATE_TIMEOUT = 2 * REQUEST_TIMEOUT + 10
# How long the last forecast is shown while the forecast cannot be updated.
FORECAST_KEEP = datetime.timedelta(hours=3)


class MeteoSwissClientResult(ClientResult):
    # Forecast attributes.
    postcode: int  # e.g. 8005
    forecast_name: str
    # Real-time weather station attributes.
    station: str | None  # e.g. BLA
    real_time_name: str | None
    # Real-time precipitation station attributes.
    precipitation_station: str | None  # e.g. BEL
    real_time_precipitation_name: str | None


type MeteoSwissConfigEntry = ConfigEntry["MeteoSwissDataUpdateCoordinator"]


class MeteoSwissDataUpdateCoordinator(DataUpdateCoordinator[MeteoSwissClientResult]):
    """Class to manage fetching MeteoSwiss data API."""

    data: MeteoSwissClientResult

    def __init__(
        self,
        hass: HomeAssistant,
        update_interval: datetime.timedelta,
        postcode: int,
        forecast_name: str,
        weather_station: str | None,
        real_time_weather_station_name: str | None,
        precipitation_station: str | None,
        real_time_precipitation_station_name: str | None,
        config_entry: ConfigEntry | None = None,
        max_age: datetime.timedelta = datetime.timedelta(minutes=DEFAULT_MAX_AGE),
    ) -> None:
        """Initialize."""
        self.max_age = max_age
        self._failing = {"forecast": False, "measurements": False}
        self._forecast_downloaded_at = dt_util.utcnow()
        self.first_error: dict[str, datetime.datetime | None] = {
            CONF_REAL_TIME_NAME: None,
            CONF_REAL_TIME_PRECIPITATION_NAME: None,
            CONF_POSTCODE: None,
        }
        self.error_raised = {
            CONF_REAL_TIME_NAME: False,
            CONF_REAL_TIME_PRECIPITATION_NAME: False,
            CONF_POSTCODE: False,
        }
        self.hass = hass
        self.postcode = postcode
        self.forecast_name = forecast_name
        _LOGGER.debug(
            "Forecast %s will be provided for post code %s every %s",
            forecast_name,
            postcode,
            update_interval,
        )

        self.weather_station = weather_station
        self.real_time_weather_station_name = real_time_weather_station_name
        if weather_station:
            _LOGGER.debug(
                "Real-time weather %s will be updated from %s every %s",
                real_time_weather_station_name,
                weather_station,
                update_interval,
            )

        self.precipitation_station = precipitation_station
        self.real_time_precipitation_station_name = real_time_precipitation_station_name
        if precipitation_station:
            _LOGGER.debug(
                "Real-time precipitation %s will be updated from %s every %s",
                real_time_precipitation_station_name,
                precipitation_station,
                update_interval,
            )

        self._display_name = "%s / %s / %s" % (
            forecast_name,
            real_time_weather_station_name,
            real_time_precipitation_station_name,
        )
        self._stations = [s for s in (weather_station, precipitation_station) if s]
        self._downloads = async_get_downloads(hass)
        _LOGGER.debug("Client obtained")

        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=update_interval,
        )

    def is_recent(self, condition: CurrentCondition) -> bool:
        """Return whether a measurement is younger than the maximum age."""
        try:
            measured = datetime.datetime.strptime(
                str(condition["date"]), "%Y%m%d%H%M"
            ).replace(tzinfo=datetime.UTC)
        except ValueError:
            return False
        recent = dt_util.utcnow() - measured <= self.max_age
        if not recent:
            _LOGGER.debug(
                "Measurement of %s from %s is older than %s",
                condition["station"],
                measured,
                self.max_age,
            )
        return recent

    @staticmethod
    def _station_issue_id(station: str, name: str) -> str:
        return f"{station}_{name}_provides_no_data_{DOMAIN}"

    def _postcode_issue_id(self) -> str:
        return f"{self.postcode}_provides_no_forecast_{DOMAIN}"

    def issue_ids(self) -> set[str]:
        """Return the IDs of the repair issues this coordinator may raise."""
        ids = {self._postcode_issue_id()}
        if self.weather_station:
            ids.add(self._station_issue_id(self.weather_station, CONF_REAL_TIME_NAME))
        if self.precipitation_station:
            ids.add(
                self._station_issue_id(
                    self.precipitation_station, CONF_REAL_TIME_PRECIPITATION_NAME
                )
            )
        return ids

    def _check_stations(
        self, condition_by_station: dict[str, CurrentCondition]
    ) -> None:
        """Raise a repair issue for a station without data for an hour."""
        for station, name in (
            (self.weather_station, CONF_REAL_TIME_NAME),
            (
                self.precipitation_station,
                CONF_REAL_TIME_PRECIPITATION_NAME,
            ),
        ):
            if station:
                if not condition_by_station.get(station):
                    # Oh no.  We could not retrieve the URL.
                    # We try 20 times.  If it does not succeed,
                    # we will induce a config error.
                    _LOGGER.warning(
                        "Station %s (%s) provided us with no real-time data",
                        station,
                        name,
                    )
                    if self.first_error[name] is None:
                        self.first_error[name] = dt_util.utcnow()

                    m = MAX_CONTINUOUS_ERROR_TIME
                    last_error = dt_util.utcnow() - cast(
                        datetime.datetime, self.first_error[name]
                    )
                    if not self.error_raised[name] and last_error > m:
                        ir.async_create_issue(
                            self.hass,
                            DOMAIN,
                            self._station_issue_id(station, name),
                            is_fixable=False,
                            is_persistent=False,
                            severity=IssueSeverity.ERROR,
                            translation_key="station_no_data",
                            translation_placeholders={
                                "station": station,
                            },
                        )
                        self.error_raised[name] = True
                else:
                    if self.error_raised[name]:
                        ir.async_delete_issue(
                            self.hass,
                            DOMAIN,
                            self._station_issue_id(station, name),
                        )
                    self.first_error[name] = None
                    self.error_raised[name] = False

    def _check_forecast(self, forecast: Forecast | None) -> None:
        """Raise a repair issue for a postal code without forecast for an hour."""
        if not forecast:
            # Oh no.  The forecast is empty.
            _LOGGER.warning(
                "Post code %s provided us with no forecast",
                self.postcode,
            )
            if self.first_error[CONF_POSTCODE] is None:
                self.first_error[CONF_POSTCODE] = dt_util.utcnow()

            m = MAX_CONTINUOUS_ERROR_TIME
            no_forecast_for = dt_util.utcnow() - cast(
                datetime.datetime, self.first_error[CONF_POSTCODE]
            )
            if not self.error_raised[CONF_POSTCODE] and no_forecast_for > m:
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    self._postcode_issue_id(),
                    is_fixable=False,
                    is_persistent=False,
                    severity=IssueSeverity.ERROR,
                    translation_key="postcode_no_data",
                    translation_placeholders={
                        "postcode": str(self.postcode),
                    },
                )
                self.error_raised[CONF_POSTCODE] = True
        else:
            if self.error_raised[CONF_POSTCODE]:
                ir.async_delete_issue(
                    self.hass,
                    DOMAIN,
                    self._postcode_issue_id(),
                )
            self.first_error[CONF_POSTCODE] = None
            self.error_raised[CONF_POSTCODE] = False

    async def _download(self, part: Awaitable[_T]) -> _T | Exception:
        """Return a download, or the error that stopped it."""
        try:
            async with asyncio.timeout(UPDATE_TIMEOUT):
                return await part
        except Exception as exc:  # The caller reports it.
            return exc

    def _part_failed(self, part: str, error: Exception) -> None:
        if not self._failing[part]:
            _LOGGER.warning(
                "Cannot update the %s from MeteoSwiss, showing the last one: %s",
                part,
                error,
            )
            self._failing[part] = True

    def _part_recovered(self, part: str) -> None:
        if self._failing[part]:
            _LOGGER.info("The %s from MeteoSwiss is available again", part)
            self._failing[part] = False

    async def _async_update_data(self) -> MeteoSwissClientResult:
        """Download forecast and measurements.

        When only one of them fails, the last data of that part is kept:
        the forecast for FORECAST_KEEP, the measurements until they are
        older than the maximum age.
        """
        downloaded_forecast, rows = await asyncio.gather(
            self._download(self._downloads.forecast(self.postcode)),
            self._download(self._downloads.measurement_rows()),
        )
        forecast_error = measurements_error = None
        forecast: Forecast | None = None
        condition: list[CurrentCondition] = []
        condition_by_station: dict[str, CurrentCondition] = {}
        try:
            if isinstance(downloaded_forecast, Exception):
                raise downloaded_forecast
            forecast = parse_forecast(downloaded_forecast)
        except Exception as exc:
            forecast_error = exc
        try:
            if isinstance(rows, Exception):
                raise rows
            weather_rows, rain_rows = rows
            condition, condition_by_station = parse_conditions(
                weather_rows, rain_rows, self._stations
            )
        except Exception as exc:
            measurements_error = exc

        previous = self.data
        error = forecast_error or measurements_error
        if error is not None and (
            previous is None or (forecast_error and measurements_error)
        ):
            # The coordinator logs the first failure and the recovery.
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(error) or repr(error)},
            ) from error

        now = dt_util.utcnow()
        if forecast_error is not None:
            self._part_failed("forecast", forecast_error)
            kept = now - self._forecast_downloaded_at <= FORECAST_KEEP
            forecast = previous["forecast"] if kept else None
        else:
            self._part_recovered("forecast")
            self._forecast_downloaded_at = now
            self._check_forecast(forecast)
        if measurements_error is not None:
            self._part_failed("measurements", measurements_error)
            condition = previous["condition"]
            condition_by_station = previous["condition_by_station"]
        else:
            self._part_recovered("measurements")
            self._check_stations(condition_by_station)

        data = ClientResult(
            name=self._display_name,
            forecast=forecast,
            condition=condition,
            condition_by_station=condition_by_station,
        )

        newdata = cast(MeteoSwissClientResult, data)
        newdata[CONF_POSTCODE] = self.postcode
        newdata[CONF_FORECAST_NAME] = self.forecast_name
        newdata[CONF_STATION] = self.weather_station
        newdata[CONF_REAL_TIME_NAME] = self.real_time_weather_station_name
        newdata[CONF_PRECIPITATION_STATION] = self.precipitation_station
        newdata[CONF_REAL_TIME_PRECIPITATION_NAME] = (
            self.real_time_precipitation_station_name
        )
        return newdata
