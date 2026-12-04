"""Tests for the diagnostics of a config entry."""

from __future__ import annotations

import json

import pytest
from homeassistant.components.diagnostics import REDACTED
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from .helpers import setup_entry


@pytest.mark.usefixtures("meteoswiss_api")
async def test_diagnostics(
    hass: HomeAssistant, hass_client: ClientSessionGenerator
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    entry = await setup_entry(hass, unique_id="4500-GRE-WHF")
    client = await hass_client()
    response = await client.get(f"/api/diagnostics/config_entry/{entry.entry_id}")
    assert response.status == 200
    body = await response.json()
    diagnostics = body["data"]

    assert diagnostics["entry"] == {
        "title": REDACTED,
        "unique_id": REDACTED,
        "version": 1,
        "minor_version": 2,
        "data": {
            "postcode": REDACTED,
            "forecast_name": REDACTED,
            "update_interval": 5,
            "station": "GRE",
            "real_time_name": REDACTED,
            "precipitation_station": "WHF",
            "real_time_precipitation_name": REDACTED,
        },
        "options": {},
    }
    assert diagnostics["coordinator"]["last_update_success"] is True
    assert diagnostics["coordinator"]["last_exception"] is None
    assert diagnostics["coordinator"]["update_interval"] == "0:05:00"
    data = diagnostics["data"]
    assert data["forecast"]["plz"] == REDACTED
    assert data["forecast"]["regionForecast"]
    assert data["condition_by_station"]["GRE"]["tre200s0"] == -0.2

    # Nothing that tells where the user lives is left.
    text = json.dumps(diagnostics)
    for secret in ("4500", "Solothurn", "Grenchen", "Riedholz"):
        assert secret not in text, secret
