"""Helpers shared by the tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meteoswiss.const import DOMAIN

from .conftest import SOLOTHURN_ENTRY_DATA

TRANSLATIONS = (
    Path(__file__).parent.parent / "custom_components" / DOMAIN / "translations"
)


def assert_errors_translated(result: dict[str, Any]) -> None:
    """Every error a form shows must be a field of the form with a translation."""
    english = json.loads((TRANSLATIONS / "en.json").read_text())
    fields = {str(field) for field in result["data_schema"].schema}
    for field, error in (result.get("errors") or {}).items():
        assert field in fields | {"base"}, f"error for unknown field {field}"
        assert error in english["config"]["error"], f"untranslated error {error}"


async def setup_entry(
    hass: HomeAssistant,
    data: dict[str, Any] | None = None,
    **kwargs: Any,
) -> MockConfigEntry:
    """Add a config entry (default: Solothurn with GRE and WHF) and set it up."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=SOLOTHURN_ENTRY_DATA if data is None else data,
        title=kwargs.pop("title", "Solothurn / Grenchen / Riedholz"),
        **kwargs,
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
