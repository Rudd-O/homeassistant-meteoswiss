"""Tests for the options flow: update interval and maximum age."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .conftest import FORECAST_RE, RECORDED_AT, SOLOTHURN_ENTRY_DATA, MeteoSwissAPI
from .helpers import TRANSLATIONS, setup_entry


def _forecast_calls(api: MeteoSwissAPI) -> int:
    return sum(1 for call in api.calls if FORECAST_RE.match(call.request.url))


async def _set_interval(hass: HomeAssistant, entry_id: str, minutes: int) -> dict:
    result = await hass.config_entries.options.async_init(entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"update_interval": minutes}
    )
    await hass.async_block_till_done()
    return result


async def test_default_is_the_interval_of_the_entry(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI
) -> None:
    entry = await setup_entry(hass, {**SOLOTHURN_ENTRY_DATA, "update_interval": 7})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    defaults = {str(f): f.default() for f in result["data_schema"].schema}
    assert defaults == {"update_interval": 7, "max_age": 60}


@pytest.mark.parametrize("interval", [0, 4])
async def test_interval_too_low(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, interval: int
) -> None:
    entry = await setup_entry(hass)
    result = await _set_interval(hass, entry.entry_id, interval)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"update_interval": "update_interval_too_low"}
    english = json.loads((TRANSLATIONS / "en.json").read_text())
    assert "update_interval_too_low" in english["options"]["error"]
    assert entry.options == {}


async def test_new_interval_is_used(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: object
) -> None:
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    entry = await setup_entry(hass)
    assert entry.runtime_data.update_interval == timedelta(minutes=5)

    result = await _set_interval(hass, entry.entry_id, 30)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"update_interval": 30, "max_age": 60}
    # The data is not changed, so a downgrade keeps working.
    assert entry.data == SOLOTHURN_ENTRY_DATA
    # The entry was reloaded with the new interval.
    assert entry.runtime_data.update_interval == timedelta(minutes=30)

    calls = _forecast_calls(meteoswiss_api)
    for minutes in (10, 20):
        freezer.tick(timedelta(minutes=10))  # type: ignore[attr-defined]
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert _forecast_calls(meteoswiss_api) == calls, minutes
    freezer.tick(timedelta(minutes=11))  # type: ignore[attr-defined]
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _forecast_calls(meteoswiss_api) == calls + 1


@pytest.mark.usefixtures("meteoswiss_api")
async def test_entries_without_interval_use_the_default(hass: HomeAssistant) -> None:
    data = {k: v for k, v in SOLOTHURN_ENTRY_DATA.items() if k != "update_interval"}
    entry = await setup_entry(hass, data)
    assert entry.runtime_data.update_interval == timedelta(minutes=5)


@pytest.mark.usefixtures("meteoswiss_api")
async def test_shorter_interval_of_older_entries_is_kept(hass: HomeAssistant) -> None:
    """Entries created with one minute, allowed before, keep working with it."""
    entry = await setup_entry(hass, {**SOLOTHURN_ENTRY_DATA, "update_interval": 1})
    assert entry.runtime_data.update_interval == timedelta(minutes=1)
