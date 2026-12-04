"""The README documents the defaults and limits the code uses."""

from __future__ import annotations

import re
from pathlib import Path

from hamsclientfork.client import REQUEST_TIMEOUT

from custom_components.meteoswiss import const, coordinator, downloads

README = (Path(__file__).parent.parent / "README.md").read_text()


def _row(setting: str) -> str:
    match = re.search(rf"^\| {re.escape(setting)} \|.*$", README, re.M)
    assert match, setting
    return match.group(0)


def test_settings_of_an_entry() -> None:
    interval = _row("Update interval")
    assert f"| {const.DEFAULT_UPDATE_INTERVAL} minutes |" in interval
    assert f"at least {const.MIN_UPDATE_INTERVAL} minutes" in interval
    max_age = _row("Maximum age of measurements")
    assert f"| {const.DEFAULT_MAX_AGE} minutes |" in max_age
    assert f"{const.MIN_MAX_AGE} to {const.MAX_MAX_AGE} minutes" in max_age


def test_fixed_values() -> None:
    timeouts = _row("Time a download may take")
    assert f"{REQUEST_TIMEOUT} seconds per request" in timeouts
    assert f"{coordinator.UPDATE_TIMEOUT} seconds per update" in timeouts
    hours = coordinator.FORECAST_KEEP.total_seconds() / 3600
    assert f"up to {hours:g} hours" in _row("Forecast shown while it cannot be updated")
    seconds = downloads.DATA_TTL.total_seconds()
    assert f"for {seconds:g} seconds" in _row(
        "Measurement files shared between entries"
    )
    minutes = downloads.PLZ_DETAIL_TTL.total_seconds() / 60
    assert f"for {minutes:g} minutes" in _row(
        "Detailed forecast (hourly conditions) kept"
    )
    assert downloads.STATIONS_TTL.days == 1
    assert "for one day" in _row("Station list kept")
    assert coordinator.MAX_CONTINUOUS_ERROR_TIME.total_seconds() == 3600
    assert "| 1 hour |" in _row(
        "Station without data, or postal code without forecast, before a repair issue"
    )


def test_yaml_keys() -> None:
    from custom_components.meteoswiss import CONFIG_SCHEMA

    keys = {str(key) for key in CONFIG_SCHEMA.schema[const.DOMAIN].schema}
    for key in keys:
        assert f"`{key}`" in README, key


def test_marketplace_link_opens_this_repository() -> None:
    import json

    manifest = json.loads(
        (
            Path(__file__).parent.parent / "custom_components/meteoswiss/manifest.json"
        ).read_text()
    )
    owner, repository = manifest["documentation"].split("github.com/")[1].split("/")
    link = (
        "https://my.home-assistant.io/redirect/marketplace_repository/"
        f"?owner={owner}&repository={repository}&category=integration"
    )
    assert link in README
    assert f"`{owner}/{repository}`" in README
