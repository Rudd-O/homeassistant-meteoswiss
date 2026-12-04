"""The sensor icons come from icons.json, loaded by Home Assistant."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.icon import async_get_icons
from homeassistant.setup import async_setup_component

from custom_components.meteoswiss.const import DOMAIN
from custom_components.meteoswiss.sensor import SENSOR_DESCRIPTIONS


async def test_icons_loaded_by_home_assistant(hass: HomeAssistant) -> None:
    """Every sensor has an icon translation that Home Assistant can load."""
    assert await async_setup_component(hass, "homeassistant", {})
    icons = await async_get_icons(hass, "entity", integrations=[DOMAIN])
    sensor_icons = icons[DOMAIN]["sensor"]
    for description in SENSOR_DESCRIPTIONS:
        assert description.icon is None, description.key
        assert sensor_icons[description.translation_key]["default"].startswith(
            "mdi:"
        ), description.key
