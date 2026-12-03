"""Tests for the repair issues raised by the integration."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.meteoswiss.const import DOMAIN

from .conftest import RECORDED_AT
from .helpers import setup_entry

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
