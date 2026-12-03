"""Helpers shared by the tests."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meteoswiss.const import DOMAIN

from .conftest import SOLOTHURN_ENTRY_DATA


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
