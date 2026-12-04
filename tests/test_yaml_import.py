"""Tests for importing the deprecated YAML configuration."""

from __future__ import annotations

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.meteoswiss.const import DOMAIN

from .conftest import RECORDED_AT

pytestmark = pytest.mark.usefixtures("meteoswiss_api")

YAML = {
    "name": "Solothurn",
    "postcode": 4500,
    "station": "GRE",
    "precipitation_station": "WHF",
    "precipitation_name": "Riedholz",
    "update_interval": 10,
}


async def test_import(hass: HomeAssistant, freezer: object) -> None:
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    assert await async_setup_component(hass, DOMAIN, {DOMAIN: YAML})
    await hass.async_block_till_done()

    entries = hass.config_entries.async_entries(DOMAIN)
    assert len(entries) == 1
    assert entries[0].title == "Solothurn"
    assert entries[0].data == {
        "postcode": 4500,
        "update_interval": 10,
        "forecast_name": "Solothurn",
        "station": "GRE",
        "real_time_name": "Solothurn",
        "precipitation_station": "WHF",
        "real_time_precipitation_name": "Riedholz",
    }
    assert ir.async_get(hass).async_get_issue(DOMAIN, "deprecated_yaml")
    assert hass.states.get("weather.solothurn") is not None


async def test_import_runs_only_once(hass: HomeAssistant) -> None:
    """The YAML is imported at every start; it must not create duplicates."""
    for _ in range(2):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_IMPORT}, data=YAML
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_import_forecast_only(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_IMPORT},
        data={"name": "Ulrichen", "postcode": 3988},
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        "postcode": 3988,
        "update_interval": 5,
        "forecast_name": "Ulrichen",
    }


async def test_invalid_yaml_is_rejected(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """A YAML configuration without postal code is reported, not imported."""
    assert not await async_setup_component(hass, DOMAIN, {DOMAIN: {"name": "X"}})
    await hass.async_block_till_done()
    assert hass.config_entries.async_entries(DOMAIN) == []
    assert "Invalid config" in caplog.text
