"""A forecast with the same stations can only be set up once."""

from __future__ import annotations

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meteoswiss.const import DOMAIN

from .conftest import RECORDED_AT, SOLOTHURN_ENTRY_DATA
from .helpers import with_station_labels

pytestmark = pytest.mark.usefixtures("meteoswiss_api")

STATION_STEP = {
    "station": "Grenchen (GRE)",
    "real_time_name": "Grenchen",
    "precipitation_station": "Riedholz / Wallierhof (WHF)",
    "real_time_precipitation_name": "Riedholz",
}


async def _run_flow(hass: HomeAssistant, stations: dict[str, str]) -> dict:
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
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], with_station_labels(result, stations)
    )
    await hass.async_block_till_done()
    return result


async def test_same_setup_twice_is_rejected(hass: HomeAssistant) -> None:
    first = await _run_flow(hass, STATION_STEP)
    assert first["type"] is FlowResultType.CREATE_ENTRY
    assert first["result"].unique_id == "4500-GRE-WHF"

    second = await _run_flow(hass, STATION_STEP)
    assert second["type"] is FlowResultType.ABORT
    assert second["reason"] == "already_configured"


async def test_other_stations_are_a_different_setup(hass: HomeAssistant) -> None:
    await _run_flow(hass, STATION_STEP)
    other = await _run_flow(
        hass,
        {
            **STATION_STEP,
            "precipitation_station": "No real-time precipitation station",
        },
    )
    assert other["type"] is FlowResultType.CREATE_ENTRY
    assert other["result"].unique_id == "4500-GRE-"


async def test_existing_entries_get_a_unique_id(
    hass: HomeAssistant, freezer: object
) -> None:
    """Entries created by older versions are migrated without changes."""
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    old = MockConfigEntry(
        domain=DOMAIN, data=SOLOTHURN_ENTRY_DATA, version=1, minor_version=1
    )
    duplicate = MockConfigEntry(
        domain=DOMAIN, data=SOLOTHURN_ENTRY_DATA, version=1, minor_version=1
    )
    old.add_to_hass(hass)
    duplicate.add_to_hass(hass)
    assert await hass.config_entries.async_setup(old.entry_id)
    await hass.async_block_till_done()

    assert old.state is ConfigEntryState.LOADED
    assert duplicate.state is ConfigEntryState.LOADED
    assert old.minor_version == duplicate.minor_version == 2
    assert dict(old.data) == SOLOTHURN_ENTRY_DATA  # data is untouched
    # Only one of two identical entries can own the unique ID.
    assert sorted([str(old.unique_id), str(duplicate.unique_id)]) == [
        "4500-GRE-WHF",
        "None",
    ]
