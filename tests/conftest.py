"""Fixtures for the MeteoSwiss integration tests.

Remote services are mocked at the HTTP level with responses recorded on
2026-12-03 around 09:20 UTC, so the real hamsclientfork library runs
against realistic data.  Tests marked ``live`` use the real services and
only run with ``--live``.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Generator
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import aiohttp
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)
from yarl import URL

from custom_components.meteoswiss.const import (
    CONF_FORECAST_NAME,
    CONF_POSTCODE,
    CONF_PRECIPITATION_STATION,
    CONF_REAL_TIME_NAME,
    CONF_REAL_TIME_PRECIPITATION_NAME,
    CONF_STATION,
    CONF_UPDATE_INTERVAL,
)

FIXTURES = Path(__file__).parent / "fixtures"

# Moment the fixtures were recorded; tests that depend on time freeze it here.
RECORDED_AT = "2026-12-03T09:25:00+00:00"

CURRENT_CONDITION_URL = (
    "https://data.geo.admin.ch/ch.meteoschweiz.messwerte-aktuell/VQHA80.csv"
)
CURRENT_PRECIPITATION_URL = (
    "https://data.geo.admin.ch/ch.meteoschweiz.messwerte-aktuell/VQHA98.csv"
)
STATION_URL = (
    "https://data.geo.admin.ch/ch.meteoschweiz.messnetz-automatisch/"
    "ch.meteoschweiz.messnetz-automatisch_fr.csv"
)
FORECAST_RE = re.compile(
    r"https://app-prod-ws\.meteoswiss-app\.ch/v2/forecast\?plz=(\d+)00.*"
)
PLZ_DETAIL_RE = re.compile(
    r"https://app-prod-ws\.meteoswiss-app\.ch/v2/plzDetail\?plz=(\d+)00.*"
)
NOMINATIM_RE = re.compile(r"https://nominatim\.openstreetmap\.org/reverse\?.*")

# name: (postal code, latitude, longitude, weather station, rain station)
LOCATIONS = {
    "Solothurn": (4500, 47.2088, 7.5323, "GRE", "WHF"),
    "Grenchen": (2540, 47.1921, 7.3958, "GRE", "NEB"),
    "Zürich": (8001, 47.3769, 8.5417, "SMA", "WAG"),
    "Ulrichen": (3988, 46.5050, 8.3080, "ULR", "FIT"),
    "Lugano": (6900, 46.0037, 8.9511, "LUG", "CTO"),
}

# Config entry data as created by the setup flow of the released versions.
SOLOTHURN_ENTRY_DATA: dict[str, Any] = {
    CONF_POSTCODE: 4500,
    CONF_FORECAST_NAME: "Solothurn",
    CONF_UPDATE_INTERVAL: 5,
    CONF_STATION: "GRE",
    CONF_REAL_TIME_NAME: "Grenchen",
    CONF_PRECIPITATION_STATION: "WHF",
    CONF_REAL_TIME_PRECIPITATION_NAME: "Riedholz",
}


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--live",
        action="store_true",
        default=False,
        help="run tests against the real MeteoSwiss services",
    )


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    if config.getoption("--live"):
        return
    skip_live = pytest.mark.skip(reason="needs --live")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable custom integrations in all tests."""


def _forecast(url: str) -> tuple[int, dict[str, str], bytes]:
    match = FORECAST_RE.match(url)
    assert match is not None
    path = FIXTURES / f"forecast_{match.group(1)}.json"
    if not path.exists():
        path = FIXTURES / "forecast_1000.json"  # MeteoSwiss answer: unknown
    return 200, {"Content-Type": "application/json"}, path.read_bytes()


def _plz_detail(url: str) -> tuple[int, dict[str, str], bytes]:
    match = PLZ_DETAIL_RE.match(url)
    assert match is not None
    path = FIXTURES / f"plzdetail_{match.group(1)}.json"
    if not path.exists():
        return 404, {"Content-Type": "text/plain"}, b"not recorded"
    return 200, {"Content-Type": "application/json"}, path.read_bytes()


def _nominatim(url: str) -> tuple[int, dict[str, str], bytes]:
    name = "nominatim_2540.json" if "lat=47.19" in url else "nominatim_4500.json"
    return 200, {"Content-Type": "application/json"}, fixture_bytes(name)


type Answer = tuple[int, dict[str, str], bytes]
type Route = str | re.Pattern[str]


@dataclass
class Call:
    """A request made to a mocked service."""

    request: SimpleNamespace
    # Always "aiohttp" (the session of Home Assistant); tests check it.
    library: str


class MeteoSwissAPI:
    """Recorded answers of the remote services, served to aiohttp.

    Tests change an answer with :meth:`replace` and see the requests made
    in :attr:`calls`.
    """

    def __init__(self) -> None:
        self.calls: list[Call] = []
        self._routes: dict[Route, Callable[[str], Answer] | Exception] = {
            FORECAST_RE: _forecast,
            PLZ_DETAIL_RE: _plz_detail,
            NOMINATIM_RE: _nominatim,
        }
        for url, name in (
            (CURRENT_CONDITION_URL, "VQHA80.csv"),
            (CURRENT_PRECIPITATION_URL, "VQHA98.csv"),
            (STATION_URL, "stations_fr.csv"),
        ):
            self.replace(
                url, body=fixture_bytes(name), content_type="binary/octet-stream"
            )

    def replace(
        self,
        url: Route,
        *,
        body: bytes | Exception = b"",
        status: int = 200,
        content_type: str = "text/plain",
    ) -> None:
        """Answer requests to url with body (or raise it) and status."""
        if isinstance(body, Exception):
            self._routes[url] = body
            return
        answer: Answer = (status, {"Content-Type": content_type}, body)
        self._routes[url] = lambda _url: answer

    def answer(self, url: str, library: str) -> Answer:
        """Return the answer to a request, or raise the configured error."""
        self.calls.append(Call(SimpleNamespace(url=url), library))
        for route, handler in self._routes.items():
            if (
                route.match(url)
                if isinstance(route, re.Pattern)
                else url.split("?")[0] == route
            ):
                if isinstance(handler, Exception):
                    raise handler
                return handler(url)
        raise AssertionError(f"no recorded answer for {url}")


@pytest.fixture
def meteoswiss_api(
    aioclient_mock: AiohttpClientMocker,
) -> Generator[MeteoSwissAPI]:
    """Serve recorded answers for every remote service."""
    api = MeteoSwissAPI()

    async def async_answer(
        method: str, url: URL, data: Any
    ) -> AiohttpClientMockResponse:
        try:
            status, headers, body = api.answer(str(url), "aiohttp")
        except aiohttp.ClientError as exc:
            return AiohttpClientMockResponse(method, url, exc=exc)
        return AiohttpClientMockResponse(
            method, url, status=status, response=body, headers=headers
        )

    aioclient_mock.get(re.compile(".*"), side_effect=async_answer)
    yield api
