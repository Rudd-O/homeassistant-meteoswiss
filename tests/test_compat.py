"""Guard against breaking changes for existing installations.

The entity IDs, unique IDs, names, units and classes below are what the
released integration (master as of 2026-12-03) creates for a config entry.
Users' automations, dashboards and long-term statistics depend on them, so
this list may only ever grow; existing rows must not change.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import (
    METRIC_SYSTEM,
    US_CUSTOMARY_SYSTEM,
    UnitSystem,
)
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meteoswiss.const import DOMAIN

from .conftest import FIXTURES, RECORDED_AT, SOLOTHURN_ENTRY_DATA, MeteoSwissAPI

ENTRY_ID = "01KTESTENTRY"

# (unique ID suffix, measurement name, unit, device class, icon)
SENSORS = [
    ("temperature", "temperature", "°C", "temperature", "mdi:thermometer"),
    ("10minrain", "10 minute rain", "mm", "precipitation", "mdi:water"),
    ("10minsun", "10 minute sun", "min", "duration", "mdi:weather-sunny"),
    ("sun_radiant", "sun irradiation", "W/m²", "irradiance", "mdi:weather-sunny"),
    ("humidity", "humidity", "%", "humidity", "mdi:water-percent"),
    ("dew_point", "dew point", "°C", "temperature", "mdi:weather-fog"),
    ("wind_direction", "wind direction", "°", None, "mdi:compass-rose"),
    ("wind_speed", "wind speed", "km/h", "wind_speed", "mdi:weather-windy"),
    ("wind_speed_max", "wind speed max", "km/h", "wind_speed", "mdi:weather-windy"),
    ("pressure", "pressure", "hPa", "atmospheric_pressure", "mdi:gauge"),
    ("pressure_qff", "pressure QFF", "hPa", "atmospheric_pressure", "mdi:gauge"),
    ("pressure_qnh", "pressure QNH", "hPa", "atmospheric_pressure", "mdi:gauge"),
]


ICONS_JSON = Path(__file__).parent.parent / "custom_components" / DOMAIN / "icons.json"


def _effective_icon(hass: HomeAssistant, entity_id: str) -> str | None:
    """Return the icon the frontend shows: state icon or icon translation."""
    state = hass.states.get(entity_id)
    assert state is not None
    if "icon" in state.attributes:
        return str(state.attributes["icon"])
    entry = er.async_get(hass).async_get(entity_id)
    assert entry is not None and entry.translation_key is not None
    icons = json.loads(ICONS_JSON.read_text())
    return str(
        icons["entity"][entity_id.split(".")[0]][entry.translation_key]["default"]
    )


def _expected() -> dict[str, tuple[str, str]]:
    """Map unique ID to (entity ID, friendly name)."""
    expected = {f"weather.{ENTRY_ID}": ("weather.solothurn", "Solothurn")}
    for key, name, *_ in SENSORS:
        for station, suffix in (("Grenchen", ""), ("Riedholz", "-precipitation")):
            friendly = f"{station} {name}"
            entity_id = "sensor." + friendly.lower().replace(" ", "_")
            expected[f"sensor.{ENTRY_ID}-{key}{suffix}"] = (entity_id, friendly)
    return expected


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=SOLOTHURN_ENTRY_DATA,
        title="Solothurn / Grenchen / Riedholz",
        entry_id=ENTRY_ID,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.mark.usefixtures("meteoswiss_api")
async def test_entity_ids_and_names_are_stable(
    hass: HomeAssistant, freezer: object
) -> None:
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    entry = await _setup(hass)
    registry = er.async_get(hass)
    entities = {
        e.unique_id: e
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    expected = _expected()
    # New entities may be added, but every existing one must still exist.
    assert set(expected) <= set(entities)
    for unique_id, (entity_id, friendly_name) in expected.items():
        assert entities[unique_id].entity_id == entity_id
        if entities[unique_id].disabled_by is not None:
            continue
        state = hass.states.get(entity_id)
        assert state is not None, entity_id
        assert state.attributes["friendly_name"] == friendly_name
    # New installations disable what Riedholz, a precipitation station,
    # does not measure.  Installations of earlier versions keep them (see
    # the upgrade test below).
    disabled = {e.entity_id for e in entities.values() if e.disabled_by is not None}
    assert disabled == {
        entity_id
        for entity_id, _ in expected.values()
        if entity_id.startswith("sensor.riedholz_")
        and entity_id != "sensor.riedholz_10_minute_rain"
    }


@pytest.mark.usefixtures("meteoswiss_api")
async def test_sensor_units_and_classes_are_stable(
    hass: HomeAssistant, freezer: object
) -> None:
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    await _setup(hass)
    for _, name, unit, device_class, icon in SENSORS:
        state = hass.states.get("sensor.grenchen_" + name.lower().replace(" ", "_"))
        assert state is not None
        entity_id = state.entity_id
        assert state.attributes["unit_of_measurement"] == unit
        # Long-term statistics depend on the state class staying the same.
        assert state.attributes["state_class"] == "measurement"
        assert _effective_icon(hass, entity_id) == icon
        if device_class is not None:
            # A device class may be added where there was none, never changed.
            assert state.attributes["device_class"] == device_class


async def test_existing_entity_ids_survive_reload(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: object
) -> None:
    """Entities registered by an older version keep their entity IDs."""
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    entry = await _setup(hass)
    registry = er.async_get(hass)
    registry.async_update_entity(
        "sensor.grenchen_temperature", new_entity_id="sensor.my_temperature"
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.my_temperature") is not None
    assert hass.states.get("sensor.grenchen_temperature") is None


@pytest.mark.parametrize(
    ("units", "release"),
    [
        (METRIC_SYSTEM, "release_metric.json"),
        (US_CUSTOMARY_SYSTEM, "release_us_customary.json"),
    ],
    ids=["metric", "us_customary"],
)
async def test_upgrade_keeps_entities_units_and_states(
    hass: HomeAssistant,
    meteoswiss_api: MeteoSwissAPI,
    hass_storage: dict[str, Any],
    freezer: object,
    units: UnitSystem,
    release: str,
) -> None:
    """Upgrade an installation of the released version in place.

    The fixture holds the entity registry and the states the released
    version produced for this entry and these recorded data, in the
    metric and the US customary unit system.
    """
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    recorded = json.loads((FIXTURES / release).read_text())
    hass_storage["core.entity_registry"] = recorded["entity_registry"]
    # Replace the empty registry of the test instance with the recorded one.
    del hass.data[er.DATA_REGISTRY]
    await er.async_load(hass)
    hass.config.units = units
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=SOLOTHURN_ENTRY_DATA,
        title="Solothurn / Grenchen / Riedholz",
        entry_id=ENTRY_ID,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    for entity_id, (old_state, old_unit) in recorded["states"].items():
        if not entity_id.startswith(("sensor.", "weather.")):
            continue
        entity = registry.async_get(entity_id)
        assert entity is not None, entity_id
        assert entity.disabled_by is None, entity_id
        state = hass.states.get(entity_id)
        assert state is not None, entity_id
        # Same value in the same unit, so long-term statistics continue.
        assert state.attributes.get("unit_of_measurement") == old_unit, entity_id
        assert state.state == old_state, entity_id
