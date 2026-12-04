"""Tests for setting up and unloading the integration."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import frame
from homeassistant.helpers import issue_registry as ir

from custom_components.meteoswiss.const import DOMAIN
from custom_components.meteoswiss.downloads import DATA_DOWNLOADS

from .conftest import FORECAST_RE, RECORDED_AT, STATION_URL, MeteoSwissAPI
from .helpers import setup_entry

pytestmark = pytest.mark.usefixtures("meteoswiss_api")


async def test_setup_and_unload(hass: HomeAssistant, freezer: object) -> None:
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    entry = await setup_entry(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("weather.solothurn") is not None
    # Runtime data lives in the entry, not in hass.data.
    assert entry.runtime_data.postcode == 4500
    assert DOMAIN not in hass.data

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert hass.states.get("weather.solothurn").state == "unavailable"


async def test_setup_retries_when_service_is_down(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI
) -> None:
    meteoswiss_api.replace(FORECAST_RE, status=503)
    entry = await setup_entry(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_forecast_only_entry(hass: HomeAssistant, freezer: object) -> None:
    """An entry without real-time stations only creates the weather entity."""
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    entry = await setup_entry(
        hass,
        {"postcode": 2540, "forecast_name": "Grenchen", "update_interval": 5},
        title="Grenchen",
    )
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.async_entity_ids("sensor") == []
    state = hass.states.get("weather.grenchen")
    assert state is not None
    assert state.state == "fog"
    # No station, so no current measurements.
    assert "temperature" not in state.attributes


async def test_setup_downloads_data_once(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: object
) -> None:
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    await setup_entry(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    downloads = [str(c.request.url).split("?")[0] for c in meteoswiss_api.calls]
    # Forecast, weather measurements, precipitation measurements, and the
    # station list, to tell whether the precipitation station measures
    # only rain.
    assert len(downloads) == 4, downloads
    assert STATION_URL in downloads


async def test_station_list_only_for_new_sensors(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: object
) -> None:
    """Once the sensors are registered, setup does not need the station list."""
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    entry = await setup_entry(hass)
    meteoswiss_api.replace(STATION_URL, status=500)
    hass.data.pop(DATA_DOWNLOADS)  # forget the station list
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert STATION_URL not in [
        c.request.url.split("?")[0] for c in meteoswiss_api.calls[4:]
    ]


async def test_coordinator_knows_its_entry(
    hass: HomeAssistant, freezer: object
) -> None:
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    with patch(
        "homeassistant.helpers.frame.report_usage", wraps=frame.report_usage
    ) as report:
        entry = await setup_entry(hass)
    coordinator = entry.runtime_data
    assert coordinator.config_entry is entry
    # Home Assistant reports coordinators that rely on the context variable.
    assert not any("ContextVar" in str(c.args) for c in report.call_args_list)


def test_parallel_updates_declared() -> None:
    from custom_components.meteoswiss import sensor, weather

    assert sensor.PARALLEL_UPDATES == 0
    assert weather.PARALLEL_UPDATES == 0


async def test_entry_without_name_explains_the_error(hass: HomeAssistant) -> None:
    entry = await setup_entry(hass, {"postcode": 4500}, entry_id="BROKEN")
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert entry.reason == (
        "The configuration entry BROKEN has no name; "
        "reconfigure it and enter a forecast name"
    )
    assert ir.async_get(hass).async_get_issue(
        DOMAIN, f"BROKEN_improperly_configured_{DOMAIN}"
    )


async def test_update_error_is_translated(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI
) -> None:
    meteoswiss_api.replace(FORECAST_RE, status=503)
    entry = await setup_entry(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.reason is not None
    assert entry.reason.startswith("Error fetching data from MeteoSwiss: 503")


async def test_data_downloaded_with_the_session_of_home_assistant(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI, freezer: object
) -> None:
    """Updates do not block: they use the aiohttp session of Home Assistant."""
    freezer.move_to(RECORDED_AT)  # type: ignore[attr-defined]
    entry = await setup_entry(hass)
    freezer.tick(300)  # type: ignore[attr-defined]
    await entry.runtime_data.async_refresh()
    # Two updates of three downloads, and the station list at setup.
    assert len(meteoswiss_api.calls) == 7
    assert {call.library for call in meteoswiss_api.calls} == {"aiohttp"}


def test_manifest_names_the_library_logger() -> None:
    """Home Assistant sets the level of these loggers with the integration's."""
    import hamsclientfork.aio
    import hamsclientfork.client

    manifest = json.loads(
        (
            Path(__file__).parent.parent / "custom_components/meteoswiss/manifest.json"
        ).read_text()
    )
    for module in (hamsclientfork.client, hamsclientfork.aio):
        assert any(
            module.__name__ == logger or module.__name__.startswith(logger + ".")
            for logger in manifest["loggers"]
        )


def test_requirements_are_pinned() -> None:
    """A new release of a dependency is only installed with a new version."""
    from packaging.requirements import Requirement

    manifest = json.loads(
        (
            Path(__file__).parent.parent / "custom_components/meteoswiss/manifest.json"
        ).read_text()
    )
    for requirement in map(Requirement, manifest["requirements"]):
        (specifier,) = requirement.specifier
        assert specifier.operator == "==", requirement


async def test_data_in_unknown_format_is_explained(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI
) -> None:
    """A changed file is reported as such, not as a KeyError."""
    meteoswiss_api.replace(
        "https://data.geo.admin.ch/ch.meteoschweiz.messwerte-aktuell/VQHA80.csv",
        body=b"Station;Datum\nGRE;202612030920\n",
    )
    entry = await setup_entry(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.reason is not None
    assert "Unexpected format of the measurements" in entry.reason


def test_update_timeout_leaves_time_for_the_forecast_retry() -> None:
    """The forecast may need two requests; the update must not cut them off."""
    from hamsclientfork.client import REQUEST_TIMEOUT

    from custom_components.meteoswiss.coordinator import UPDATE_TIMEOUT

    assert UPDATE_TIMEOUT > 2 * REQUEST_TIMEOUT


async def test_manifest_is_valid(hass: HomeAssistant) -> None:
    """Home Assistant reads the manifest; keys are in the order hassfest wants."""
    from homeassistant.loader import async_get_integration

    integration = await async_get_integration(hass, DOMAIN)
    assert integration.integration_type == "service"
    assert str(integration.version) == integration.manifest["version"]
    manifest = json.loads(
        (
            Path(__file__).parent.parent / "custom_components/meteoswiss/manifest.json"
        ).read_text()
    )
    keys = list(manifest)
    assert keys[:2] == ["domain", "name"]
    assert keys[2:] == sorted(keys[2:])
