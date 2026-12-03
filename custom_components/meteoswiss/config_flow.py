"""Config flow to configure the Meteo-Swiss integration."""

import logging
import re
from typing import Any

import requests
import voluptuous as vol
from hamsclientfork import StationType, meteoSwissClient
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.issue_registry import IssueSeverity

from .const import (
    CONF_FORECAST_NAME,
    CONF_LAT,
    CONF_LON,
    CONF_POSTCODE,
    CONF_PRECIPITATION_NAME,
    CONF_PRECIPITATION_STATION,
    CONF_REAL_TIME_NAME,
    CONF_REAL_TIME_PRECIPITATION_NAME,
    CONF_STATION,
    CONF_UPDATE_INTERVAL,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    STATION_URL,
    USER_AGENT,
    entry_unique_id,
    update_interval,
)

_LOGGER = logging.getLogger(__name__)


NO_STATION = "No real-time weather station"
NO_PRECIPITATION_STATION = "No real-time precipitation station"


# The settings of an entry the reconfiguration flow replaces.
_RECONFIGURABLE = (
    CONF_POSTCODE,
    CONF_FORECAST_NAME,
    CONF_STATION,
    CONF_REAL_TIME_NAME,
    CONF_PRECIPITATION_STATION,
    CONF_REAL_TIME_PRECIPITATION_NAME,
)


def _label(choices: dict[str, str], code: str | None) -> str:
    """Return the label of a station; the first (no station) if it is gone."""
    for label, value in choices.items():
        if code and value == code:
            return label
    return next(iter(choices))


def _validate_stations(
    user_input: dict[str, Any],
    weather_stations: dict[str, str],
    precipitation_stations: dict[str, str],
    errors: dict[str, str],
) -> tuple[str | None, str | None, str | None, str | None]:
    """Check the chosen stations and their names.

    Return weather station, its name, precipitation station and its name;
    None for a station that is not used.  Problems are added to errors.
    """
    weather_station = weather_stations.get(user_input[CONF_STATION])
    real_time_weather_name = None
    if weather_station is None:
        errors[CONF_STATION] = "invalid_station_name"
    elif weather_station:
        real_time_weather_name = user_input.get(CONF_REAL_TIME_NAME, "").strip()
        if not real_time_weather_name:
            errors[CONF_REAL_TIME_NAME] = "empty_name"
        # Weather station codes have three characters.
        if not re.match(r"^\w{3}$", weather_station):
            errors[CONF_STATION] = "invalid_station_name"
    precipitation_station = precipitation_stations.get(
        user_input[CONF_PRECIPITATION_STATION]
    )
    real_time_precipitation_name = None
    if precipitation_station is None:
        errors[CONF_PRECIPITATION_STATION] = "invalid_station_name"
    elif precipitation_station:
        # Precipitation station codes have three or five characters
        # (e.g. WHF, AGSTE); membership in the list was checked above.
        real_time_precipitation_name = user_input.get(
            CONF_REAL_TIME_PRECIPITATION_NAME, ""
        ).strip()
        if not real_time_precipitation_name:
            errors[CONF_REAL_TIME_PRECIPITATION_NAME] = "empty_name"
    return (
        weather_station or None,
        real_time_weather_name,
        precipitation_station or None,
        real_time_precipitation_name,
    )


class MeteoSwissFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):  # type:ignore
    VERSION = 1
    MINOR_VERSION = 2

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Return the options flow."""
        return MeteoSwissOptionsFlow()

    def __init__(self):
        """Init FlowHandler."""
        super().__init__()
        self._lat = None
        self._lon = None
        self._postcode = None
        self._forecast_name = None
        self._update_interval = None

    async def async_step_user(self, user_input=None):
        """Handle a flow initiated by the user.

        In this step, we collect the latitude and longitude.
        """

        _LOGGER.debug(
            "step user: starting with lat %s lon %s post %s",
            self._lat,
            self._lon,
            self._postcode,
        )

        def data_schema(lat, lon):
            return vol.Schema(
                {
                    vol.Required(
                        CONF_LAT,
                        default=lat,
                    ): float,
                    vol.Required(
                        CONF_LON,
                        default=lon,
                    ): float,
                }
            )

        errors = {}
        if user_input is not None:
            if user_input[CONF_LAT] > 90 or user_input[CONF_LAT] < -90:
                errors[CONF_LAT] = "lat"
            if user_input[CONF_LON] > 180 or user_input[CONF_LON] < -180:
                errors[CONF_LON] = "lon"
            schema = data_schema(user_input[CONF_LAT], user_input[CONF_LON])
        else:
            schema = data_schema(
                self.hass.config.latitude,
                self.hass.config.longitude,
            )

        if errors or user_input is None:
            return self.async_show_form(
                step_id="user", data_schema=schema, errors=errors
            )

        self._lat = user_input[CONF_LAT]
        self._lon = user_input[CONF_LON]
        _LOGGER.debug(
            "step user: continuing with lat %s lon %s post %s",
            self._lat,
            self._lon,
            self._postcode,
        )
        return await self.async_step_user_two()

    async def async_step_user_two(self, user_input=None):
        """Handle the second step of setup.

        In this step we collect the postal code, the name of the forecast,
        and the update interval.
        """

        _LOGGER.debug(
            "step user two: starting with lat %s lon %s post %s",
            self._lat,
            self._lon,
            self._postcode,
        )

        def data_schema(postcode, name, interval):
            return vol.Schema(
                {
                    vol.Required(
                        CONF_POSTCODE,
                        default=postcode,
                    ): str,
                    vol.Required(
                        CONF_FORECAST_NAME,
                        default=name,
                    ): str,
                    vol.Required(
                        CONF_UPDATE_INTERVAL,
                        default=interval,
                    ): int,
                }
            )

        client = await self.hass.async_add_executor_job(
            meteoSwissClient,
            "No display name",
            user_input.get(CONF_POSTCODE) if user_input else None,
        )

        errors = {}
        if user_input is not None:
            if not re.match(r"^\d{4}$", str(user_input[CONF_POSTCODE])):
                errors[CONF_POSTCODE] = "invalid_postcode"
            if not str(user_input[CONF_FORECAST_NAME]).strip():
                errors[CONF_FORECAST_NAME] = "forecast_name_empty"
            # check if the station name is 3 character
            if user_input[CONF_UPDATE_INTERVAL] < 1:
                errors[CONF_UPDATE_INTERVAL] = "update_interval_too_low"

            schema = data_schema(
                user_input[CONF_POSTCODE],
                user_input[CONF_FORECAST_NAME],
                user_input[CONF_UPDATE_INTERVAL],
            )
        else:
            try:
                geodata = await self.hass.async_add_executor_job(
                    client.getGeoData,
                    self._lat,
                    self._lon,
                    USER_AGENT,
                )
                guessed_postal_code = str(
                    geodata.get("address", {}).get(
                        "postcode",
                        "",
                    )
                )
                guessed_address = " ".join(
                    x.strip()
                    for x in str(
                        geodata.get(
                            "display_name",
                            "",
                        )
                    ).split(",")[:3]
                )
            except Exception:
                errors[CONF_POSTCODE] = "cannot_query_postcode"
                errors[CONF_FORECAST_NAME] = "cannot_query_address"
                guessed_postal_code = ""
                guessed_address = ""

            schema = data_schema(
                guessed_postal_code,
                guessed_address,
                DEFAULT_UPDATE_INTERVAL,
            )

        if errors or user_input is None:
            return self.async_show_form(
                step_id="user_two", data_schema=schema, errors=errors
            )

        self._postcode = int(user_input[CONF_POSTCODE])
        self._forecast_name = user_input[CONF_FORECAST_NAME].strip()
        self._update_interval = int(user_input[CONF_UPDATE_INTERVAL])
        _LOGGER.debug(
            "step user two: continuing with lat %s lon %s post %s name %s",
            self._lat,
            self._lon,
            self._postcode,
            self._forecast_name,
        )
        return await self.async_step_user_three()

    async def _get_all_weather_stations_and_closest_one(
        self, client, lat, lon
    ) -> tuple[str, str, str]:
        return await self._get_all_stations_and_closest_one(
            client, lat, lon, station_type=StationType.WEATHER
        )

    async def _get_all_precipitation_stations_and_closest_one(
        self, client, lat, lon
    ) -> tuple[str, str, str]:
        return await self._get_all_stations_and_closest_one(
            client, lat, lon, station_type=StationType.PRECIPITATION
        )

    async def _get_all_stations_and_closest_one(
        self, client, lat, lon, station_type
    ) -> tuple[str, str, str]:
        default_station = await self.hass.async_add_executor_job(
            client.get_closest_station,
            lat,
            lon,
            station_type,
        )
        if default_station:
            default_station_name = await self.hass.async_add_executor_job(
                client.get_station_name, default_station
            )
        else:
            default_station_name = ""
        all_stations = await self._station_choices(client, station_type)
        return default_station, default_station_name, all_stations

    async def _station_choices(
        self, client: meteoSwissClient, station_type: StationType
    ) -> dict[str, str]:
        """Return the stations of a type, labels to codes; first no station."""
        stations = await self.hass.async_add_executor_job(
            client.get_all_stations,
            station_type,
        )
        none_label = (
            NO_PRECIPITATION_STATION
            if station_type == StationType.PRECIPITATION
            else NO_STATION
        )
        choices = {none_label: ""}
        choices.update(
            {"%s (%s)" % (value["name"], key): key for key, value in stations.items()}
        )
        return choices

    async def async_step_user_three(self, user_input=None):
        """Handle the step of setup."""
        _LOGGER.debug(
            "step user three: continuing with lat %s lon %s post %s",
            self._lat,
            self._lon,
            self._postcode,
        )

        def data_schema(
            name,
            weather_station,
            weather_stations,
            precipitation_name,
            precipitation_station,
            precipitation_stations,
        ):
            return vol.Schema(
                {
                    vol.Required(
                        CONF_STATION,
                        default=weather_station,
                    ): vol.In(list(weather_stations)),
                    vol.Optional(
                        CONF_REAL_TIME_NAME,
                        default=name,
                    ): str,
                    vol.Required(
                        CONF_PRECIPITATION_STATION,
                        default=precipitation_station,
                    ): vol.In(list(precipitation_stations)),
                    vol.Optional(
                        CONF_REAL_TIME_PRECIPITATION_NAME,
                        default=precipitation_name,
                    ): str,
                }
            )

        client = await self.hass.async_add_executor_job(
            meteoSwissClient,
            "No display name",
            self._postcode,
        )

        try:
            (
                default_weather_station,
                default_weather_station_name,
                weather_stations,
            ) = await self._get_all_weather_stations_and_closest_one(
                client,
                self._lat,
                self._lon,
            )

            (
                default_precipitation_station,
                default_precipitation_station_name,
                precipitation_stations,
            ) = await self._get_all_precipitation_stations_and_closest_one(
                client,
                self._lat,
                self._lon,
            )
        except requests.RequestException as exc:
            _LOGGER.warning("Cannot download the MeteoSwiss station list: %s", exc)
            return self.async_abort(reason="cannot_connect")

        errors: dict[str, str] = {}
        if user_input is not None:
            (
                weather_station,
                real_time_weather_name,
                precipitation_station,
                real_time_precipitation_name,
            ) = _validate_stations(
                user_input, weather_stations, precipitation_stations, errors
            )

            schema = data_schema(
                user_input[CONF_REAL_TIME_NAME],
                user_input[CONF_STATION],
                weather_stations,
                user_input[CONF_REAL_TIME_PRECIPITATION_NAME],
                user_input[CONF_PRECIPITATION_STATION],
                precipitation_stations,
            )
        else:
            if default_weather_station:
                default_station_selection = "%s (%s)" % (
                    default_weather_station_name,
                    default_weather_station,
                )
            else:
                default_station_selection = NO_STATION
            if default_precipitation_station:
                default_precipitation_station_selection = "%s (%s)" % (
                    default_precipitation_station_name,
                    default_precipitation_station,
                )
            else:
                default_precipitation_station_selection = NO_PRECIPITATION_STATION
            default_weather_station_name = default_weather_station_name or ""
            default_precipitation_station_name = (
                default_precipitation_station_name or ""
            )

            schema = data_schema(
                default_weather_station_name,
                default_station_selection,
                weather_stations,
                default_precipitation_station_name,
                default_precipitation_station_selection,
                precipitation_stations,
            )

        if errors or user_input is None:
            return self.async_show_form(
                step_id="user_three",
                data_schema=schema,
                errors=errors,
                description_placeholders={
                    "station_url": STATION_URL,
                },
            )

        data = {
            CONF_POSTCODE: self._postcode,
            CONF_FORECAST_NAME: self._forecast_name,
            CONF_UPDATE_INTERVAL: self._update_interval,
        }
        if weather_station and real_time_weather_name:
            data.update(
                {
                    CONF_STATION: weather_station,
                    CONF_REAL_TIME_NAME: real_time_weather_name,
                }
            )
        if precipitation_station and real_time_precipitation_name:
            data.update(
                {
                    CONF_PRECIPITATION_STATION: precipitation_station,
                    CONF_REAL_TIME_PRECIPITATION_NAME: real_time_precipitation_name,
                }
            )

        title = self._forecast_name
        if real_time_weather_name:
            title += f" / {real_time_weather_name}"
        if real_time_precipitation_name:
            title += f" / {real_time_precipitation_name}"

        _LOGGER.debug(
            "step user three: finishing with %s",
            data,
        )
        await self.async_set_unique_id(entry_unique_id(data))
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=title,
            data=data,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Change the postal code, the stations and their names of an entry.

        The entities and their IDs are kept; their devices follow the stations.
        """
        entry = self._get_reconfigure_entry()
        client = await self.hass.async_add_executor_job(
            meteoSwissClient, "No display name", entry.data[CONF_POSTCODE]
        )
        try:
            weather_stations = await self._station_choices(client, StationType.WEATHER)
            precipitation_stations = await self._station_choices(
                client, StationType.PRECIPITATION
            )
        except requests.RequestException as exc:
            _LOGGER.warning("Cannot download the MeteoSwiss station list: %s", exc)
            return self.async_abort(reason="cannot_connect")

        errors: dict[str, str] = {}
        if user_input is not None:
            if not re.match(r"^\d{4}$", str(user_input[CONF_POSTCODE])):
                errors[CONF_POSTCODE] = "invalid_postcode"
            forecast_name = str(user_input[CONF_FORECAST_NAME]).strip()
            if not forecast_name:
                errors[CONF_FORECAST_NAME] = "forecast_name_empty"
            (
                weather_station,
                real_time_weather_name,
                precipitation_station,
                real_time_precipitation_name,
            ) = _validate_stations(
                user_input, weather_stations, precipitation_stations, errors
            )
            if not errors:
                data: dict[str, Any] = {
                    key: value
                    for key, value in entry.data.items()
                    if key not in _RECONFIGURABLE
                }
                data[CONF_POSTCODE] = int(user_input[CONF_POSTCODE])
                data[CONF_FORECAST_NAME] = forecast_name
                if weather_station:
                    data[CONF_STATION] = weather_station
                    data[CONF_REAL_TIME_NAME] = real_time_weather_name
                if precipitation_station:
                    data[CONF_PRECIPITATION_STATION] = precipitation_station
                    data[CONF_REAL_TIME_PRECIPITATION_NAME] = (
                        real_time_precipitation_name
                    )
                unique_id = entry_unique_id(data)
                if unique_id != entry.unique_id:
                    await self.async_set_unique_id(unique_id)
                    self._abort_if_unique_id_configured()
                title = " / ".join(
                    name
                    for name in (
                        forecast_name,
                        real_time_weather_name,
                        real_time_precipitation_name,
                    )
                    if name
                )
                return self.async_update_reload_and_abort(
                    entry, unique_id=unique_id, title=title, data=data
                )
            suggested = user_input
        else:
            suggested = {
                CONF_POSTCODE: str(entry.data[CONF_POSTCODE]),
                # As in async_setup_entry, for entries of older versions.
                CONF_FORECAST_NAME: entry.data.get(CONF_FORECAST_NAME)
                or entry.data.get(CONF_REAL_TIME_NAME)
                or entry.data.get(CONF_NAME, ""),
                CONF_STATION: _label(weather_stations, entry.data.get(CONF_STATION)),
                CONF_REAL_TIME_NAME: entry.data.get(CONF_REAL_TIME_NAME, ""),
                CONF_PRECIPITATION_STATION: _label(
                    precipitation_stations, entry.data.get(CONF_PRECIPITATION_STATION)
                ),
                CONF_REAL_TIME_PRECIPITATION_NAME: entry.data.get(
                    CONF_REAL_TIME_PRECIPITATION_NAME, ""
                ),
            }
        schema = vol.Schema(
            {
                vol.Required(CONF_POSTCODE): str,
                vol.Required(CONF_FORECAST_NAME): str,
                vol.Required(CONF_STATION): vol.In(list(weather_stations)),
                vol.Optional(CONF_REAL_TIME_NAME): str,
                vol.Required(CONF_PRECIPITATION_STATION): vol.In(
                    list(precipitation_stations)
                ),
                vol.Optional(CONF_REAL_TIME_PRECIPITATION_NAME): str,
            }
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
            description_placeholders={"station_url": STATION_URL},
        )

    async def async_step_import(self, import_config: dict[str, Any]):
        """Import a config entry."""
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            "deprecated_yaml",
            is_fixable=False,
            severity=IssueSeverity.WARNING,
            translation_key="deprecated_yaml",
        )

        data = {
            CONF_POSTCODE: import_config[CONF_POSTCODE],
            CONF_UPDATE_INTERVAL: import_config.get(
                CONF_UPDATE_INTERVAL,
                DEFAULT_UPDATE_INTERVAL,
            ),
            CONF_FORECAST_NAME: import_config[CONF_NAME],
        }
        if import_config.get(CONF_STATION):
            data[CONF_STATION] = import_config[CONF_STATION]
            data[CONF_REAL_TIME_NAME] = import_config[CONF_NAME]
        if import_config.get(CONF_PRECIPITATION_STATION):
            data[CONF_PRECIPITATION_STATION] = import_config[CONF_PRECIPITATION_STATION]
            data[CONF_REAL_TIME_PRECIPITATION_NAME] = import_config.get(
                CONF_PRECIPITATION_NAME, import_config[CONF_NAME]
            )

        # The YAML configuration is imported at every start of Home Assistant.
        self._async_abort_entries_match(data)
        await self.async_set_unique_id(entry_unique_id(data))
        self._abort_if_unique_id_configured()

        return self.async_create_entry(
            title=data[CONF_FORECAST_NAME],
            data=data,
        )


class MeteoSwissOptionsFlow(config_entries.OptionsFlow):
    """Change the update interval of an entry."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_UPDATE_INTERVAL] < 1:
                errors[CONF_UPDATE_INTERVAL] = "update_interval_too_low"
            else:
                return self.async_create_entry(data=user_input)
        interval = update_interval(self.config_entry)
        if user_input is not None:
            interval = user_input[CONF_UPDATE_INTERVAL]
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {vol.Required(CONF_UPDATE_INTERVAL, default=interval): int}
            ),
            errors=errors,
        )
