"""Tests for the repair issues raised by the integration."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.meteoswiss.const import DOMAIN

from .conftest import RECORDED_AT
from .helpers import setup_entry, with_station_labels

pytestmark = pytest.mark.usefixtures("meteoswiss_api")


async def _advance(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: int
) -> None:
    """Let time pass in update-interval steps, letting each update finish."""
    for _ in range(minutes // 5):
        freezer.tick(timedelta(minutes=5))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_station_without_data_raises_issue_after_an_hour(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(RECORDED_AT)
    await setup_entry(
        hass,
        {
            "postcode": 4500,
            "forecast_name": "Solothurn",
            "update_interval": 5,
            "station": "XXX",  # a station that was decommissioned
            "real_time_name": "Gone",
        },
    )
    registry = ir.async_get(hass)
    issue_id = f"XXX_real_time_name_provides_no_data_{DOMAIN}"
    await _advance(hass, freezer, 30)
    assert registry.async_get_issue(DOMAIN, issue_id) is None
    await _advance(hass, freezer, 35)
    issue = registry.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_key == "station_no_data"
    assert issue.translation_placeholders == {"station": "XXX"}


async def test_postcode_without_forecast_raises_issue_after_an_hour(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(RECORDED_AT)
    await setup_entry(
        hass, {"postcode": 1000, "forecast_name": "Nowhere", "update_interval": 5}
    )
    registry = ir.async_get(hass)
    issue_id = f"1000_provides_no_forecast_{DOMAIN}"
    await _advance(hass, freezer, 30)
    assert registry.async_get_issue(DOMAIN, issue_id) is None
    await _advance(hass, freezer, 35)
    issue = registry.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_key == "postcode_no_data"


async def _reconfigure(hass: HomeAssistant, entry_id: str, **changes: str) -> None:
    entry = hass.config_entries.async_get_entry(entry_id)
    assert entry is not None
    result = await entry.start_reconfigure_flow(hass)
    user_input = {
        str(field): (field.description or {}).get("suggested_value")
        for field in result["data_schema"].schema
    }
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], with_station_labels(result, {**user_input, **changes})
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful", result.get("errors")


async def test_reconfiguring_a_gone_station_removes_the_issue(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(RECORDED_AT)
    entry = await setup_entry(
        hass,
        {
            "postcode": 4500,
            "forecast_name": "Solothurn",
            "update_interval": 5,
            "station": "XXX",
            "real_time_name": "Gone",
        },
    )
    registry = ir.async_get(hass)
    issue_id = f"XXX_real_time_name_provides_no_data_{DOMAIN}"
    await _advance(hass, freezer, 65)
    assert registry.async_get_issue(DOMAIN, issue_id) is not None

    await _reconfigure(
        hass, entry.entry_id, station="Grenchen (GRE)", real_time_name="Grenchen"
    )
    assert registry.async_get_issue(DOMAIN, issue_id) is None
    # The entity now gets the measurements of Grenchen; the recorded ones
    # are more than an hour old by now, so it does not show them.
    assert entry.runtime_data.data["condition_by_station"]["GRE"]["tre200s0"] == -0.2
    assert hass.states.get("sensor.gone_temperature").state == "unavailable"
    await _advance(hass, freezer, 65)
    assert not [i for i in registry.issues.values() if i.domain == DOMAIN]


async def test_reconfiguring_a_postcode_without_forecast_removes_the_issue(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(RECORDED_AT)
    entry = await setup_entry(
        hass, {"postcode": 1000, "forecast_name": "Nowhere", "update_interval": 5}
    )
    registry = ir.async_get(hass)
    issue_id = f"1000_provides_no_forecast_{DOMAIN}"
    await _advance(hass, freezer, 65)
    assert registry.async_get_issue(DOMAIN, issue_id) is not None

    await _reconfigure(hass, entry.entry_id, postcode="4500")
    assert registry.async_get_issue(DOMAIN, issue_id) is None
    assert hass.states.get("weather.nowhere").state != "unavailable"


async def test_issue_of_a_station_another_entry_uses_is_kept(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(RECORDED_AT)
    data = {
        "postcode": 4500,
        "forecast_name": "Solothurn",
        "update_interval": 5,
        "station": "XXX",
        "real_time_name": "Gone",
    }
    first = await setup_entry(hass, data)
    await setup_entry(hass, {**data, "postcode": 2540, "forecast_name": "Grenchen"})
    registry = ir.async_get(hass)
    issue_id = f"XXX_real_time_name_provides_no_data_{DOMAIN}"
    await _advance(hass, freezer, 65)
    assert registry.async_get_issue(DOMAIN, issue_id) is not None
    assert await hass.config_entries.async_unload(first.entry_id)
    assert registry.async_get_issue(DOMAIN, issue_id) is not None


async def test_reconfiguring_an_entry_without_name_repairs_it(
    hass: HomeAssistant,
) -> None:
    entry = await setup_entry(hass, {"postcode": 4500, "update_interval": 5})
    issue_id = f"{entry.entry_id}_improperly_configured_{DOMAIN}"
    registry = ir.async_get(hass)
    assert registry.async_get_issue(DOMAIN, issue_id) is not None

    await _reconfigure(hass, entry.entry_id, forecast_name="Solothurn")
    assert entry.state is ConfigEntryState.LOADED
    assert registry.async_get_issue(DOMAIN, issue_id) is None
