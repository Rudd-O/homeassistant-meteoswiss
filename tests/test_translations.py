"""Consistency checks for the translation files."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from .helpers import TRANSLATIONS

LANGUAGES = sorted(p.stem for p in TRANSLATIONS.glob("*.json"))


def _flatten(data: dict[str, Any], prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in data.items():
        if isinstance(value, dict):
            flat.update(_flatten(value, f"{prefix}{key}."))
        else:
            flat[f"{prefix}{key}"] = value
    return flat


def _load(language: str) -> dict[str, str]:
    path: Path = TRANSLATIONS / f"{language}.json"
    return _flatten(json.loads(path.read_text(encoding="utf-8")))


ENGLISH = _load("en")


@pytest.mark.parametrize("language", LANGUAGES)
def test_same_keys_as_english(language: str) -> None:
    keys = set(_load(language))
    assert sorted(set(ENGLISH) - keys) == [], "missing translations"
    assert sorted(keys - set(ENGLISH)) == [], "translations not in English"


@pytest.mark.parametrize("language", LANGUAGES)
def test_same_placeholders_as_english(language: str) -> None:
    for key, text in _load(language).items():
        expected = set(re.findall(r"{(\w+)}", ENGLISH[key]))
        assert set(re.findall(r"{(\w+)}", text)) == expected, key


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_escaped_line_breaks(language: str) -> None:
    """A doubly escaped \\n shows as a backslash and an n instead of a break."""
    for key, text in _load(language).items():
        assert "\\n" not in text, key
