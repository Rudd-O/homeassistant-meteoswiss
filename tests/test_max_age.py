"""Outdated measurements are not shown (maximum age, an option)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .conftest import (
    CURRENT_CONDITION_URL,
    RECORDED_AT,
    SOLOTHURN_ENTRY_DATA,
    MeteoSwissAPI,
    fixture_bytes,
)
from .helpers import TRANSLATIONS, setup_entry

# The recorded measurements were taken at 09:20 UTC, RECORDED_AT is 09:25.


async def _advance(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: int
) -> None:
    for _ in range(minutes // 5):
        freezer.tick(timedelta(minutes=5))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)


def _temperature(hass: HomeAssistant) -> str:
    return hass.states.get("sensor.grenchen_temperature").state


@pytest.mark.usefixtures("meteoswiss_api")
async def test_measurements_older_than_an_hour_are_unavailable(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """A station that stops reporting does not show its last value forever."""
    freezer.move_to(RECORDED_AT)
    await setup_entry(hass)
    assert _temperature(hass) == "-0.2"
    await _advance(hass, freezer, 55)  # 10:20, measured an hour ago
    assert _temperature(hass) == "-0.2"
    await _advance(hass, freezer, 5)  # 10:25
    assert _temperature(hass) == "unavailable"
    weather = hass.states.get("weather.solothurn")
    # The forecast is still shown; the outdated temperature is not.
    assert weather.state not in ("unavailable", "unknown")
    assert "temperature" not in weather.attributes


async def test_new_measurement_is_shown_again(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(RECORDED_AT)
    await setup_entry(hass)
    await _advance(hass, freezer, 65)
    assert _temperature(hass) == "unavailable"
    meteoswiss_api.replace(
        CURRENT_CONDITION_URL,
        body=fixture_bytes("VQHA80.csv").replace(b";202612030920;", b";202612031020;"),
    )
    await _advance(hass, freezer, 5)
    assert _temperature(hass) == "-0.2"


@pytest.mark.usefixtures("meteoswiss_api")
async def test_maximum_age_is_an_option(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(RECORDED_AT)
    entry = await setup_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"update_interval": 5, "max_age": 120}
    )
    await hass.async_block_till_done()
    assert entry.options == {"update_interval": 5, "max_age": 120}
    await _advance(hass, freezer, 115)  # measured 120 minutes ago
    assert _temperature(hass) == "-0.2"
    await _advance(hass, freezer, 5)
    assert _temperature(hass) == "unavailable"


@pytest.mark.usefixtures("meteoswiss_api")
@pytest.mark.parametrize("minutes", [29, 1441])
async def test_maximum_age_out_of_range(hass: HomeAssistant, minutes: int) -> None:
    entry = await setup_entry(hass, SOLOTHURN_ENTRY_DATA)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"update_interval": 5, "max_age": minutes}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"max_age": "max_age_out_of_range"}
    english = (TRANSLATIONS / "en.json").read_text()
    assert "max_age_out_of_range" in english
    assert entry.options == {}
