"""Tests for the setup flow."""

from __future__ import annotations

import json
import logging
from typing import Any
from unittest.mock import patch

import aiohttp
import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.meteoswiss.const import DOMAIN

from .conftest import (
    LOCATIONS,
    NOMINATIM_RE,
    STATION_URL,
    MeteoSwissAPI,
    fixture_bytes,
)
from .helpers import (
    TRANSLATIONS,
    assert_errors_translated,
    station_options,
    with_station_labels,
)

pytestmark = pytest.mark.usefixtures("meteoswiss_api")


async def _start(hass: HomeAssistant, lat: float, lon: float) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"latitude": lat, "longitude": lon}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user_two"
    return result


def _default(result: dict[str, Any], key: str) -> Any:
    for field in result["data_schema"].schema:
        if field == key:
            return field.default()
    raise KeyError(key)


async def test_full_flow(hass: HomeAssistant) -> None:
    result = await _start(hass, 47.2088, 7.5323)
    # Postal code guessed from OpenStreetMap.
    assert _default(result, "postcode") == "4500"
    assert _default(result, "update_interval") == 5

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "4500", "forecast_name": "Solothurn", "update_interval": 5},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user_three"
    # Closest stations are preselected.
    assert _default(result, "station") == "Grenchen (GRE), 9 km"
    assert _default(result, "real_time_name") == "Grenchen"
    assert (
        _default(result, "precipitation_station") == "Riedholz / Wallierhof (WHF), 4 km"
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        with_station_labels(
            result,
            {
                "station": "Grenchen (GRE)",
                "real_time_name": "Grenchen",
                "precipitation_station": "Riedholz / Wallierhof (WHF)",
                "real_time_precipitation_name": "Riedholz",
            },
        ),
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Solothurn / Grenchen / Riedholz"
    assert result["data"] == {
        "postcode": 4500,
        "forecast_name": "Solothurn",
        "update_interval": 5,
        "station": "GRE",
        "real_time_name": "Grenchen",
        "precipitation_station": "WHF",
        "real_time_precipitation_name": "Riedholz",
    }
    assert hass.states.get("sensor.grenchen_temperature") is not None


@pytest.mark.parametrize("location", sorted(LOCATIONS))
async def test_closest_stations_are_proposed(
    hass: HomeAssistant, location: str
) -> None:
    plz, lat, lon, station, rain = LOCATIONS[location]
    result = await _start(hass, lat, lon)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": str(plz), "forecast_name": location, "update_interval": 5},
    )
    assert result["step_id"] == "user_three"
    assert f"({station})," in _default(result, "station")
    assert f"({rain})," in _default(result, "precipitation_station")


async def test_invalid_postcode(hass: HomeAssistant) -> None:
    result = await _start(hass, 47.2088, 7.5323)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "45000", "forecast_name": "Solothurn", "update_interval": 5},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"postcode": "invalid_postcode"}
    assert_errors_translated(result)


@pytest.mark.parametrize("interval", [0, 4])
async def test_update_interval_too_low(hass: HomeAssistant, interval: int) -> None:
    """MeteoSwiss measures every ten minutes; five minutes is the minimum."""
    result = await _start(hass, 47.2088, 7.5323)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "4500", "forecast_name": "Solothurn", "update_interval": interval},
    )
    assert result["errors"] == {"update_interval": "update_interval_too_low"}
    assert_errors_translated(result)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "4500", "forecast_name": "Solothurn", "update_interval": 5},
    )
    assert result["step_id"] == "user_three"


@pytest.mark.parametrize(
    ("latitude", "longitude", "errors"),
    [
        (91.0, 7.5, {"latitude": "lat"}),
        (47.2, -181.0, {"longitude": "lon"}),
        (-91.0, 181.0, {"latitude": "lat", "longitude": "lon"}),
    ],
)
async def test_invalid_position(
    hass: HomeAssistant, latitude: float, longitude: float, errors: dict[str, str]
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"latitude": latitude, "longitude": longitude}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == errors
    assert_errors_translated(result)


async def test_empty_forecast_name(hass: HomeAssistant) -> None:
    result = await _start(hass, 47.2088, 7.5323)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "4500", "forecast_name": "  ", "update_interval": 5},
    )
    assert result["errors"] == {"forecast_name": "forecast_name_empty"}
    assert_errors_translated(result)


async def _to_station_step(hass: HomeAssistant) -> dict[str, Any]:
    result = await _start(hass, 47.2088, 7.5323)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "4500", "forecast_name": "Solothurn", "update_interval": 5},
    )
    assert result["step_id"] == "user_three"
    return result


@pytest.mark.parametrize(
    ("selection", "code"),
    [("Riedholz / Wallierhof (WHF)", "WHF"), ("Stetten (AGSTE)", "AGSTE")],
)
async def test_precipitation_station_without_weather_station(
    hass: HomeAssistant, selection: str, code: str
) -> None:
    result = await _to_station_step(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        with_station_labels(
            result,
            {
                "station": "No real-time weather station",
                "real_time_name": "",
                "precipitation_station": selection,
                "real_time_precipitation_name": "Rain",
            },
        ),
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Solothurn / Rain"
    assert result["data"] == {
        "postcode": 4500,
        "forecast_name": "Solothurn",
        "update_interval": 5,
        "precipitation_station": code,
        "real_time_precipitation_name": "Rain",
    }


async def test_five_letter_precipitation_station(hass: HomeAssistant) -> None:
    result = await _to_station_step(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        with_station_labels(
            result,
            {
                "station": "Grenchen (GRE)",
                "real_time_name": "Grenchen",
                "precipitation_station": "Stetten (AGSTE)",
                "real_time_precipitation_name": "Stetten",
            },
        ),
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["precipitation_station"] == "AGSTE"


async def test_no_station_available(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI
) -> None:
    """Without any station the flow still offers a forecast-only entry."""
    header = fixture_bytes("stations_fr.csv").split(b"\n")[0] + b"\n"
    meteoswiss_api.replace(STATION_URL, body=header)
    result = await _to_station_step(hass)
    assert result["type"] is FlowResultType.FORM
    assert _default(result, "station") == "No real-time weather station"
    assert (
        _default(result, "precipitation_station")
        == "No real-time precipitation station"
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "station": "No real-time weather station",
            "precipitation_station": "No real-time precipitation station",
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        "postcode": 4500,
        "forecast_name": "Solothurn",
        "update_interval": 5,
    }


async def test_station_lists_offer_matching_none_option(hass: HomeAssistant) -> None:
    result = await _to_station_step(hass)
    schema = {str(field): field for field in result["data_schema"].schema}
    weather = result["data_schema"].schema[schema["station"]].container
    rain = result["data_schema"].schema[schema["precipitation_station"]].container
    assert weather[0] == "No real-time weather station"
    assert rain[0] == "No real-time precipitation station"
    assert any("(GRE)" in label for label in weather)
    assert not any("(GRE)" in label for label in rain)
    assert any("(AGSTE)" in label for label in rain)
    assert not any("(AGSTE)" in label for label in weather)


async def test_station_list_unreachable(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI
) -> None:
    meteoswiss_api.replace(
        STATION_URL, body=aiohttp.ClientConnectionError("unreachable")
    )
    result = await _start(hass, 47.2088, 7.5323)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "4500", "forecast_name": "Solothurn", "update_interval": 5},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"
    english = json.loads((TRANSLATIONS / "en.json").read_text())
    assert "cannot_connect" in english["config"]["abort"]


async def test_flow_uses_the_session_of_home_assistant(
    hass: HomeAssistant, meteoswiss_api: MeteoSwissAPI
) -> None:
    """The flow does not block: it uses the aiohttp session of Home Assistant."""
    result = await _start(hass, 47.2088, 7.5323)
    await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "4500", "forecast_name": "Solothurn", "update_interval": 5},
    )
    urls = [call.request.url.split("?")[0] for call in meteoswiss_api.calls]
    assert "https://nominatim.openstreetmap.org/reverse" in urls
    assert STATION_URL in urls
    assert {call.library for call in meteoswiss_api.calls} == {"aiohttp"}


async def test_postcode_cannot_be_guessed(
    hass: HomeAssistant,
    meteoswiss_api: MeteoSwissAPI,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When OpenStreetMap fails, the user enters postal code and name."""
    meteoswiss_api.replace(NOMINATIM_RE, status=503)
    result = await _start(hass, 47.2088, 7.5323)
    assert result["errors"] == {
        "postcode": "cannot_query_postcode",
        "forecast_name": "cannot_query_address",
    }
    assert_errors_translated(result)
    assert _default(result, "postcode") == ""
    warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert any("Cannot guess the postal code" in r.getMessage() for r in warnings)
    # Logs end up in bug reports; the position is where the user lives.
    assert not any("47.2088" in r.getMessage() for r in warnings)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "4500", "forecast_name": "Solothurn", "update_interval": 5},
    )
    assert result["step_id"] == "user_three"


async def test_station_list_in_unknown_format(
    hass: HomeAssistant,
    meteoswiss_api: MeteoSwissAPI,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A changed station list aborts with an explanation, not a crash."""
    meteoswiss_api.replace(STATION_URL, body=b"Name;Code\nGrenchen;GRE\n")
    result = await _start(hass, 47.2088, 7.5323)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"postcode": "4500", "forecast_name": "Solothurn", "update_interval": 5},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "invalid_data"
    english = json.loads((TRANSLATIONS / "en.json").read_text())
    assert "invalid_data" in english["config"]["abort"]
    assert "Cannot read the MeteoSwiss station list" in caplog.text


async def test_unexpected_error(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """Any other error aborts with a message instead of a crashed flow."""
    result = await _start(hass, 47.2088, 7.5323)
    with patch(
        "custom_components.meteoswiss.downloads.SharedDownloads.stations",
        side_effect=RuntimeError("boom"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"postcode": "4500", "forecast_name": "Solothurn", "update_interval": 5},
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "unknown"
    english = json.loads((TRANSLATIONS / "en.json").read_text())
    assert "unknown" in english["config"]["abort"]
    assert "Unexpected error while reading the station list" in caplog.text


async def test_closest_stations_come_first(hass: HomeAssistant) -> None:
    """After "no station", the three closest stations with their distance."""
    result = await _to_station_step(hass)
    for key in ("station", "precipitation_station"):
        labels = station_options(result, key)
        closest = labels[1:4]
        distances = [
            int(label.rsplit(", ", 1)[1].removesuffix(" km")) for label in closest
        ]
        assert distances == sorted(distances), key
        # The closest is preselected.
        assert _default(result, key) == closest[0]
        # The others follow by name, without distance.
        others = labels[4:]
        assert not any(label.endswith(" km") for label in others)
        assert others == sorted(others)
    assert station_options(result, "station")[1:4] == [
        "Grenchen (GRE), 9 km",
        "Koppigen (KOP), 11 km",
        "Wynau (WYN), 20 km",
    ]
