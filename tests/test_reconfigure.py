"""Tests for the reconfiguration flow."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import patch

import aiohttp
import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.meteoswiss.const import DOMAIN
from custom_components.meteoswiss.downloads import DATA_DOWNLOADS

from .conftest import RECORDED_AT, SOLOTHURN_ENTRY_DATA, STATION_URL, MeteoSwissAPI
from .helpers import (
    TRANSLATIONS,
    assert_errors_translated,
    setup_entry,
    station_options,
    with_station_labels,
)

ZURICH = {
    "postcode": "8001",
    "forecast_name": "Zürich",
    "station": "Zürich / Fluntern (SMA)",
    "real_time_name": "Fluntern",
    "precipitation_station": "Waldegg (WAG)",
    "real_time_precipitation_name": "Waldegg",
}


async def _start(hass: HomeAssistant, entry_id: str) -> dict[str, Any]:
    entry = hass.config_entries.async_get_entry(entry_id)
    assert entry is not None
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    return result


def _suggested(result: dict[str, Any]) -> dict[str, Any]:
    return {
        str(field): (field.description or {}).get("suggested_value")
        for field in result["data_schema"].schema
    }


@pytest.fixture(autouse=True)
def _frozen(freezer: Any) -> None:
    freezer.move_to(RECORDED_AT)


@pytest.mark.usefixtures("meteoswiss_api")
async def test_current_settings_are_suggested(hass: HomeAssistant) -> None:
    entry = await setup_entry(hass)
    result = await _start(hass, entry.entry_id)
    assert _suggested(result) == {
        "postcode": "4500",
        "forecast_name": "Solothurn",
        # Distances from the current weather station.
        "station": "Grenchen (GRE), 0 km",
        "real_time_name": "Grenchen",
        "precipitation_station": "Riedholz / Wallierhof (WHF), 13 km",
        "real_time_precipitation_name": "Riedholz",
    }


@pytest.mark.usefixtures("meteoswiss_api")
async def test_change_location_keeps_entities(hass: HomeAssistant) -> None:
    entry = await setup_entry(hass)
    unique_id = f"sensor.{entry.entry_id}-temperature"
    assert hass.states.get("sensor.grenchen_temperature").state == "-0.2"

    result = await _start(hass, entry.entry_id)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], with_station_labels(result, ZURICH)
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    english = json.loads((TRANSLATIONS / "en.json").read_text())
    assert "reconfigure_successful" in english["config"]["abort"]

    assert entry.data == {
        "postcode": 8001,
        "forecast_name": "Zürich",
        "update_interval": 5,
        "station": "SMA",
        "real_time_name": "Fluntern",
        "precipitation_station": "WAG",
        "real_time_precipitation_name": "Waldegg",
    }
    assert entry.title == "Zürich / Fluntern / Waldegg"
    assert entry.unique_id == "8001-SMA-WAG"
    # Same entity, same entity ID, now measured at Fluntern.
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("sensor", DOMAIN, unique_id) == (
        "sensor.grenchen_temperature"
    )
    state = hass.states.get("sensor.grenchen_temperature")
    assert state.state == "-0.6"
    assert state.attributes["friendly_name"] == "Fluntern temperature"
    entity = registry.async_get("sensor.grenchen_temperature")
    device = dr.async_get(hass).async_get(entity.device_id)
    assert device.name == "Fluntern"
    weather = hass.states.get("weather.solothurn")
    assert weather.attributes["friendly_name"] == "Zürich"


@pytest.mark.usefixtures("meteoswiss_api")
async def test_remove_precipitation_station(hass: HomeAssistant) -> None:
    entry = await setup_entry(hass)
    result = await _start(hass, entry.entry_id)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            **_suggested(result),
            "precipitation_station": "No real-time precipitation station",
            "real_time_precipitation_name": "",
        },
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert "precipitation_station" not in entry.data
    assert "real_time_precipitation_name" not in entry.data
    assert entry.title == "Solothurn / Grenchen"
    assert entry.unique_id == "4500-GRE-"
    assert hass.states.get("sensor.grenchen_temperature").state == "-0.2"


@pytest.mark.usefixtures("meteoswiss_api")
async def test_cannot_take_the_settings_of_another_entry(hass: HomeAssistant) -> None:
    entry = await setup_entry(hass)
    other = await setup_entry(
        hass,
        {
            "postcode": 8001,
            "forecast_name": "Zürich",
            "update_interval": 5,
            "station": "SMA",
            "real_time_name": "Fluntern",
            "precipitation_station": "WAG",
            "real_time_precipitation_name": "Waldegg",
        },
        unique_id="8001-SMA-WAG",
        title="Zürich",
    )
    result = await _start(hass, entry.entry_id)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], with_station_labels(result, ZURICH)
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data == SOLOTHURN_ENTRY_DATA
    assert other.data["postcode"] == 8001


@pytest.mark.usefixtures("meteoswiss_api")
@pytest.mark.parametrize(
    ("change", "errors"),
    [
        ({"postcode": "45"}, {"postcode": "invalid_postcode"}),
        ({"forecast_name": "  "}, {"forecast_name": "forecast_name_empty"}),
        ({"real_time_name": " "}, {"real_time_name": "empty_name"}),
        (
            {"real_time_precipitation_name": ""},
            {"real_time_precipitation_name": "empty_name"},
        ),
    ],
)
async def test_invalid_input(
    hass: HomeAssistant, change: dict[str, str], errors: dict[str, str]
) -> None:
    entry = await setup_entry(hass)
    result = await _start(hass, entry.entry_id)
    user_input = {**_suggested(result), **change}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors
    assert_errors_translated(result)
    # The input is shown again.
    assert _suggested(result) == user_input
    assert entry.data == SOLOTHURN_ENTRY_DATA


async def test_station_list_unreachable(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI
) -> None:
    entry = await setup_entry(hass)
    meteoswiss_api.replace(
        STATION_URL, body=aiohttp.ClientConnectionError("unreachable")
    )
    hass.data.pop(DATA_DOWNLOADS)  # the station list kept by setup expired
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


@pytest.mark.usefixtures("meteoswiss_api")
async def test_entry_of_old_version_without_forecast_name(
    hass: HomeAssistant,
) -> None:
    """Entries of old versions may only have real-time names."""
    data = {k: v for k, v in SOLOTHURN_ENTRY_DATA.items() if k != "forecast_name"}
    entry = await setup_entry(hass, data)
    result = await _start(hass, entry.entry_id)
    assert _suggested(result)["forecast_name"] == "Grenchen"
    assert entry.source == config_entries.SOURCE_USER


def _device_serials(hass: HomeAssistant, entry_id: str) -> set[str | None]:
    registry = dr.async_get(hass)
    return {
        device.serial_number
        for device in dr.async_entries_for_config_entry(registry, entry_id)
    }


@pytest.mark.usefixtures("meteoswiss_api")
async def test_devices_of_old_stations_are_removed(hass: HomeAssistant) -> None:
    entry = await setup_entry(hass)
    assert _device_serials(hass, entry.entry_id) == {"4500", "GRE", "WHF"}
    result = await _start(hass, entry.entry_id)
    await hass.config_entries.flow.async_configure(
        result["flow_id"], with_station_labels(result, ZURICH)
    )
    await hass.async_block_till_done()
    assert _device_serials(hass, entry.entry_id) == {"8001", "SMA", "WAG"}
    # The entities moved to the new devices and were kept.
    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, entry.entry_id)
    assert len(entities) == 25
    assert all(entity.device_id for entity in entities)


@pytest.mark.usefixtures("meteoswiss_api")
async def test_sensors_of_a_removed_station_are_removed(hass: HomeAssistant) -> None:
    entry = await setup_entry(hass)
    registry = er.async_get(hass)
    assert registry.async_get("sensor.riedholz_temperature") is not None
    result = await _start(hass, entry.entry_id)
    await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            **_suggested(result),
            "precipitation_station": "No real-time precipitation station",
            "real_time_precipitation_name": "",
        },
    )
    await hass.async_block_till_done()
    assert _device_serials(hass, entry.entry_id) == {"4500", "GRE"}
    assert registry.async_get("sensor.riedholz_temperature") is None
    assert hass.states.get("sensor.riedholz_temperature") is None
    assert registry.async_get("sensor.grenchen_temperature") is not None


@pytest.mark.usefixtures("meteoswiss_api")
async def test_reload_keeps_devices(hass: HomeAssistant) -> None:
    entry = await setup_entry(hass)
    devices = _device_serials(hass, entry.entry_id)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert _device_serials(hass, entry.entry_id) == devices
    registry = er.async_get(hass)
    assert len(er.async_entries_for_config_entry(registry, entry.entry_id)) == 25


async def test_station_list_in_unknown_format(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI
) -> None:
    entry = await setup_entry(hass)
    meteoswiss_api.replace(STATION_URL, body=b"Name;Code\nGrenchen;GRE\n")
    hass.data.pop(DATA_DOWNLOADS)  # the station list kept by setup expired
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "invalid_data"


async def test_unexpected_error(hass: HomeAssistant) -> None:
    entry = await setup_entry(hass)
    with patch(
        "custom_components.meteoswiss.downloads.SharedDownloads.stations",
        side_effect=RuntimeError("boom"),
    ):
        result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "unknown"


@pytest.mark.usefixtures("meteoswiss_api")
async def test_stations_closest_to_the_entry_come_first(hass: HomeAssistant) -> None:
    """Without the setup location, distances are from the current station."""
    entry = await setup_entry(hass)
    result = await _start(hass, entry.entry_id)
    weather = station_options(result, "station")
    assert weather[1] == "Grenchen (GRE), 0 km"
    assert _suggested(result)["station"] == "Grenchen (GRE), 0 km"
    assert all(label.endswith(" km") for label in weather[1:4])
