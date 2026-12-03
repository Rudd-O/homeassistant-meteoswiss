"""Sensors of the measurements of the MeteoSwiss stations.

The columns of the measurements are described in
https://data.geo.admin.ch/ch.meteoschweiz.messwerte-aktuell/info/VQHA80_de.txt
(times in UTC, missing values as "-"):

tre200s0  °C    air temperature 2 m above ground, current value
rre150z0  mm    precipitation, 10 minute sum
sre000z0  min   sunshine duration, 10 minute sum
gre000z0  W/m²  global radiation, 10 minute mean
ure200s0  %     relative humidity 2 m above ground, current value
tde200s0  °C    dew point 2 m above ground, current value
dkl010z0  °     wind direction, 10 minute mean
fu3010z0  km/h  wind speed, 10 minute mean
fu3010z1  km/h  gust peak (one second), maximum
prestas0  hPa   pressure at station level (QFE), current value
pp0qffs0  hPa   pressure reduced to sea level (QFF), current value
pp0qnhs0  hPa   pressure reduced to sea level, standard atmosphere (QNH)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from hamsclientfork.client import StationType
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    UnitOfIrradiance,
    UnitOfPressure,
    UnitOfRatio,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType

from .const import CONF_POSTCODE, CONF_PRECIPITATION_STATION, CONF_STATION
from .coordinator import MeteoSwissConfigEntry, MeteoSwissDataUpdateCoordinator
from .entity import MeteoSwissEntity, station_device

_LOGGER = logging.getLogger(__name__)

# All entities are updated by the coordinator; no limit is needed.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class MeteoSwissSensorEntityDescription(SensorEntityDescription):
    """Describes a measurement of a MeteoSwiss station."""

    # Column of the measurement in the MeteoSwiss data (see above).
    data_id: str
    # English name; entity IDs are made of it in any language.
    object_id_name: str
    state_class: SensorStateClass | str | None = SensorStateClass.MEASUREMENT


# The keys are part of the unique IDs and must not change.
SENSOR_DESCRIPTIONS: tuple[MeteoSwissSensorEntityDescription, ...] = (
    MeteoSwissSensorEntityDescription(
        key="temperature",
        translation_key="temperature",
        object_id_name="temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        icon="mdi:thermometer",
        device_class=SensorDeviceClass.TEMPERATURE,
        data_id="tre200s0",
    ),
    MeteoSwissSensorEntityDescription(
        key="10minrain",
        translation_key="rain_10min",
        object_id_name="10 minute rain",
        native_unit_of_measurement="mm",
        icon="mdi:water",
        device_class=SensorDeviceClass.PRECIPITATION,
        data_id="rre150z0",
    ),
    MeteoSwissSensorEntityDescription(
        key="10minsun",
        translation_key="sunshine_10min",
        object_id_name="10 minute sun",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        icon="mdi:weather-sunny",
        data_id="sre000z0",
    ),
    MeteoSwissSensorEntityDescription(
        key="sun_radiant",
        translation_key="irradiance",
        object_id_name="sun irradiation",
        native_unit_of_measurement=UnitOfIrradiance.WATTS_PER_SQUARE_METER,
        icon="mdi:weather-sunny",
        device_class=SensorDeviceClass.IRRADIANCE,
        data_id="gre000z0",
    ),
    MeteoSwissSensorEntityDescription(
        key="humidity",
        translation_key="humidity",
        object_id_name="humidity",
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        icon="mdi:water-percent",
        device_class=SensorDeviceClass.HUMIDITY,
        data_id="ure200s0",
    ),
    MeteoSwissSensorEntityDescription(
        key="dew_point",
        translation_key="dew_point",
        object_id_name="dew point",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        icon="mdi:weather-fog",
        data_id="tde200s0",
    ),
    MeteoSwissSensorEntityDescription(
        key="wind_direction",
        translation_key="wind_direction",
        object_id_name="wind direction",
        native_unit_of_measurement=DEGREE,
        icon="mdi:compass-rose",
        data_id="dkl010z0",
    ),
    MeteoSwissSensorEntityDescription(
        key="wind_speed",
        translation_key="wind_speed",
        object_id_name="wind speed",
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        icon="mdi:weather-windy",
        data_id="fu3010z0",
    ),
    MeteoSwissSensorEntityDescription(
        key="wind_speed_max",
        translation_key="wind_gust",
        object_id_name="wind speed max",
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        icon="mdi:weather-windy",
        data_id="fu3010z1",
    ),
    # Station pressure (QFE): the air pressure measured at the station's
    # elevation, without any adjustment.
    MeteoSwissSensorEntityDescription(
        key="pressure",
        translation_key="pressure",
        object_id_name="pressure",
        native_unit_of_measurement=UnitOfPressure.HPA,
        icon="mdi:gauge",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        data_id="prestas0",
    ),
    # QFF: pressure reduced to sea level with the actual temperatures, used by
    # meteorologists for weather maps.
    MeteoSwissSensorEntityDescription(
        key="pressure_qff",
        translation_key="pressure_qff",
        object_id_name="pressure QFF",
        native_unit_of_measurement=UnitOfPressure.HPA,
        icon="mdi:gauge",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        data_id="pp0qffs0",
    ),
    # QNH: pressure reduced to sea level with the standard atmosphere (ISA),
    # used by pilots so altimeters show the height above sea level.
    MeteoSwissSensorEntityDescription(
        key="pressure_qnh",
        translation_key="pressure_qnh",
        object_id_name="pressure QNH",
        native_unit_of_measurement=UnitOfPressure.HPA,
        icon="mdi:gauge",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        data_id="pp0qnhs0",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MeteoSwissConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensors of the weather and the precipitation station."""
    coordinator = entry.runtime_data
    for station_type, station in (
        (StationType.WEATHER, coordinator.weather_station),
        (StationType.PRECIPITATION, coordinator.precipitation_station),
    ):
        if not station:
            _LOGGER.debug("No %s station configured, no sensors for it", station_type)
            continue
        async_add_entities(
            MeteoSwissSensor(entry.entry_id, description, coordinator, station_type)
            for description in SENSOR_DESCRIPTIONS
        )


class MeteoSwissSensor(MeteoSwissEntity, SensorEntity):
    """A measurement of a MeteoSwiss station."""

    # Named "<station device> <measurement>", e.g. "Grenchen temperature".
    _attr_has_entity_name = True
    entity_description: MeteoSwissSensorEntityDescription

    def __init__(
        self,
        integration_id: str,
        description: MeteoSwissSensorEntityDescription,
        coordinator: MeteoSwissDataUpdateCoordinator,
        station_type: StationType,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._station_type = station_type
        self._attr_device_info = station_device(
            integration_id, coordinator, station_type
        )
        self._attr_unique_id = "sensor.%s-%s%s" % (
            integration_id,
            description.key,
            "-precipitation" if station_type == StationType.PRECIPITATION else "",
        )
        self._data = coordinator.data
        self._attr_station = coordinator.data[
            CONF_STATION
            if station_type == StationType.WEATHER
            else CONF_PRECIPITATION_STATION
        ]
        self._attr_postcode = coordinator.data[CONF_POSTCODE]

    @property
    def suggested_object_id(self) -> str | None:
        """Keep entity IDs in English, as in earlier versions, in any language.

        Home Assistant prefixes the device (station) name.
        """
        return self.entity_description.object_id_name

    def _measurement(self) -> StateType:
        """Return the measurement, or None if the station has none."""
        conditions = self._data["condition_by_station"].get(self._attr_station)
        if not conditions:
            return None
        return conditions.get(self.entity_description.data_id)

    @property
    def native_value(self) -> StateType:
        return self._measurement()

    @property
    def available(self) -> bool:
        """Return True if the last update worked and the station has a value."""
        return super().available and self._measurement() is not None

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle data update."""
        self._data = self.coordinator.data
        self.async_write_ha_state()
