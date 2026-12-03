"""Lifecycle of MeteoSwiss."""

import datetime
import logging
from typing import Literal

import voluptuous as vol
from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry
from homeassistant.const import CONF_NAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.issue_registry import IssueSeverity
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_FORECAST_NAME,
    CONF_POSTCODE,
    CONF_PRECIPITATION_NAME,
    CONF_PRECIPITATION_STATION,
    CONF_REAL_TIME_NAME,
    CONF_REAL_TIME_PRECIPITATION_NAME,
    CONF_STATION,
    CONF_UPDATE_INTERVAL,
    DOMAIN,
    entry_unique_id,
    max_age,
    update_interval,
)
from .coordinator import (
    MeteoSwissClientResult,
    MeteoSwissConfigEntry,
    MeteoSwissDataUpdateCoordinator,
)
from .entity import current_devices

__all__ = [
    "MeteoSwissClientResult",
    "MeteoSwissConfigEntry",
    "MeteoSwissDataUpdateCoordinator",
]

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR, Platform.WEATHER]

# The deprecated YAML configuration, imported into a config entry at startup.
CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: vol.Schema(
            {
                vol.Required(CONF_NAME): cv.string,
                vol.Required(CONF_POSTCODE): vol.Coerce(int),
                vol.Optional(CONF_STATION): cv.string,
                vol.Optional(CONF_PRECIPITATION_STATION): cv.string,
                vol.Optional(CONF_PRECIPITATION_NAME): cv.string,
                vol.Optional(CONF_UPDATE_INTERVAL): vol.Coerce(int),
            },
            extra=vol.ALLOW_EXTRA,
        )
    },
    extra=vol.ALLOW_EXTRA,
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> Literal[True]:
    """Setup via old entry in configuration.yaml."""
    _LOGGER.debug("Async setup: meteoswiss")

    conf = config.get(DOMAIN)
    if conf is None:
        return True

    hass.async_create_task(
        hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_IMPORT}, data=conf
        )
    )
    _LOGGER.debug("END Async setup: meteoswiss")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: MeteoSwissConfigEntry) -> bool:
    """Set up a MeteoSwiss forecast and its stations from a config entry."""
    _LOGGER.debug("Current configuration: %s", entry.data)
    improperly_configured = f"{entry.entry_id}_improperly_configured_{DOMAIN}"
    name = entry.data.get(
        CONF_FORECAST_NAME,
        entry.data.get(
            CONF_REAL_TIME_NAME,
            entry.data.get(CONF_NAME, ""),
        ),
    )
    if not name:
        entry_id = entry.entry_id
        ir.async_create_issue(
            hass,
            DOMAIN,
            improperly_configured,
            is_fixable=False,
            is_persistent=False,
            severity=IssueSeverity.ERROR,
            translation_key="improperly_configured",
            translation_placeholders={
                "entry_id": entry_id,
            },
        )
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="improperly_configured",
            translation_placeholders={"entry_id": entry_id},
        )

    # The entry may have been repaired by a reconfiguration.
    ir.async_delete_issue(hass, DOMAIN, improperly_configured)

    interval = datetime.timedelta(minutes=update_interval(entry))
    coordinator = MeteoSwissDataUpdateCoordinator(
        hass,
        interval,
        entry.data[CONF_POSTCODE],
        forecast_name=entry.data.get(CONF_FORECAST_NAME, name),
        weather_station=entry.data.get(CONF_STATION, None),
        real_time_weather_station_name=entry.data.get(CONF_REAL_TIME_NAME, None),
        precipitation_station=entry.data.get(CONF_PRECIPITATION_STATION, None),
        real_time_precipitation_station_name=entry.data.get(
            CONF_REAL_TIME_PRECIPITATION_NAME, None
        ),
        config_entry=entry,
        max_age=datetime.timedelta(minutes=max_age(entry)),
    )
    await coordinator.async_config_entry_first_refresh()

    entry.async_on_unload(entry.add_update_listener(update_listener))

    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(
        entry,
        PLATFORMS,
    )
    _remove_stale_devices(hass, entry, coordinator)

    return True


def _remove_stale_devices(
    hass: HomeAssistant,
    entry: MeteoSwissConfigEntry,
    coordinator: MeteoSwissDataUpdateCoordinator,
) -> None:
    """Remove the devices of stations the entry no longer uses.

    Their entities are removed with them.
    """
    current = {
        identifier
        for device in current_devices(entry.entry_id, coordinator)
        for identifier in device["identifiers"]
    }
    registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if not device.identifiers & current:
            _LOGGER.debug("Removing the device %s of an old station", device.name)
            registry.async_update_device(
                device.id, remove_config_entry_id=entry.entry_id
            )


async def async_migrate_entry(
    hass: HomeAssistant, entry: MeteoSwissConfigEntry
) -> bool:
    """Migrate entries created by older versions.  The data is not changed."""
    if entry.version > 1:
        # Created by a newer version of the integration; cannot downgrade.
        return False
    if entry.minor_version < 2:
        # 1.2: entries get a unique ID, unless an identical entry has it.
        unique_id = entry_unique_id(entry.data)
        taken = any(
            other.unique_id == unique_id
            for other in hass.config_entries.async_entries(DOMAIN)
            if other.entry_id != entry.entry_id
        )
        hass.config_entries.async_update_entry(
            entry,
            unique_id=entry.unique_id or (None if taken else unique_id),
            minor_version=2,
        )
        _LOGGER.debug("Migrated %s to 1.2, unique ID %s", entry.title, entry.unique_id)
    return True


async def update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Update listener."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: MeteoSwissConfigEntry) -> bool:
    """Unload a config entry."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    # Its stations or postal code may change before it is set up again;
    # remove the issues it raised, unless another entry uses them.
    in_use = {
        issue_id
        for other in hass.config_entries.async_loaded_entries(DOMAIN)
        if other.entry_id != entry.entry_id
        for issue_id in other.runtime_data.issue_ids()
    }
    for issue_id in entry.runtime_data.issue_ids() - in_use:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
    return True
