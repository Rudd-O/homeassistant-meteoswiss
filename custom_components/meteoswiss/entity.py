"""Base entity and devices of MeteoSwiss."""

from __future__ import annotations

from hamsclientfork.client import StationType
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import MeteoSwissDataUpdateCoordinator

MANUFACTURER = "MeteoSwiss"
WEBSITE = "https://www.meteoswiss.admin.ch"


def forecast_device(
    entry_id: str, coordinator: MeteoSwissDataUpdateCoordinator
) -> DeviceInfo:
    """Return the device of the forecast for a postal code."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry_id}_forecast")},
        name=coordinator.forecast_name,
        manufacturer=MANUFACTURER,
        model="Local forecast",
        serial_number=str(coordinator.postcode),
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=WEBSITE,
    )


def station_device(
    entry_id: str,
    coordinator: MeteoSwissDataUpdateCoordinator,
    station_type: StationType,
) -> DeviceInfo:
    """Return the device of a real-time weather or precipitation station."""
    if station_type == StationType.PRECIPITATION:
        code = coordinator.precipitation_station
        name = coordinator.real_time_precipitation_station_name
        model = "Precipitation station"
    else:
        code = coordinator.weather_station
        name = coordinator.real_time_weather_station_name
        model = "Weather station"
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry_id}_{station_type.value}_{code}")},
        name=name,
        manufacturer=MANUFACTURER,
        model=model,
        serial_number=code,
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=WEBSITE,
    )


def current_devices(
    entry_id: str, coordinator: MeteoSwissDataUpdateCoordinator
) -> list[DeviceInfo]:
    """Return the devices of the forecast and the configured stations."""
    devices = [forecast_device(entry_id, coordinator)]
    if coordinator.weather_station:
        devices.append(station_device(entry_id, coordinator, StationType.WEATHER))
    if coordinator.precipitation_station:
        devices.append(station_device(entry_id, coordinator, StationType.PRECIPITATION))
    return devices


class MeteoSwissEntity(CoordinatorEntity[MeteoSwissDataUpdateCoordinator]):
    """An entity whose data comes from the MeteoSwiss coordinator."""
