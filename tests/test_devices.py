"""Entities are grouped into a forecast device and one device per station."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.meteoswiss.const import DOMAIN

from .conftest import RECORDED_AT
from .helpers import setup_entry

pytestmark = pytest.mark.usefixtures("meteoswiss_api")


async def test_devices(hass: HomeAssistant, freezer: object) -> None:
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    entry = await setup_entry(hass, entry_id="ENTRY")
    devices = {
        d.name: d
        for d in dr.async_entries_for_config_entry(dr.async_get(hass), "ENTRY")
    }
    assert set(devices) == {"Solothurn", "Grenchen", "Riedholz"}
    forecast = devices["Solothurn"]
    assert forecast.identifiers == {(DOMAIN, "ENTRY_forecast")}
    assert forecast.manufacturer == "MeteoSwiss"
    assert forecast.model == "Local forecast"
    assert forecast.serial_number == "4500"
    assert forecast.entry_type is dr.DeviceEntryType.SERVICE
    assert devices["Grenchen"].model == "Weather station"
    assert devices["Grenchen"].serial_number == "GRE"
    assert devices["Riedholz"].model == "Precipitation station"
    assert devices["Riedholz"].serial_number == "WHF"

    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    by_device: dict[str, list[str]] = {}
    for entity in entities:
        assert entity.device_id is not None, entity.entity_id
        device = dr.async_get(hass).async_get(entity.device_id)
        by_device.setdefault(device.name, []).append(entity.entity_id)
    assert by_device["Solothurn"] == ["weather.solothurn"]
    assert len(by_device["Grenchen"]) == 12
    assert len(by_device["Riedholz"]) == 12
    assert "sensor.grenchen_temperature" in by_device["Grenchen"]


@pytest.mark.parametrize(
    ("language", "temperature", "rain"),
    [
        ("en", "Grenchen temperature", "Riedholz 10 minute rain"),
        ("de", "Grenchen Temperatur", "Riedholz Niederschlag 10 Minuten"),
        ("fr", "Grenchen température", "Riedholz pluie sur 10 minutes"),
        ("it", "Grenchen temperatura", "Riedholz pioggia in 10 minuti"),
    ],
)
async def test_entity_names_are_translated(
    hass: HomeAssistant, freezer: object, language: str, temperature: str, rain: str
) -> None:
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    hass.config.language = language
    await setup_entry(hass)
    # Entity IDs are the same in every language, as in earlier versions;
    # only the displayed names are translated.
    state = hass.states.get("sensor.grenchen_temperature")
    assert state.attributes["friendly_name"] == temperature
    state = hass.states.get("sensor.riedholz_10_minute_rain")
    assert state.attributes["friendly_name"] == rain
    assert hass.states.get("weather.solothurn").attributes["friendly_name"] == (
        "Solothurn"
    )


@pytest.mark.usefixtures("meteoswiss_api")
async def test_current_identifiers_match_the_devices(hass: HomeAssistant) -> None:
    """Stale devices are found by identifiers built without reading DeviceInfo."""
    from custom_components.meteoswiss.entity import current_identifiers

    entry = await setup_entry(hass)
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    registered = {i for device in devices for i in device.identifiers}
    assert registered == current_identifiers(entry.entry_id, entry.runtime_data)
    assert len(devices) == 3
