"""The quality scale file lists every rule with a valid status."""

from __future__ import annotations

from pathlib import Path

import yaml

QUALITY_SCALE = (
    Path(__file__).parent.parent / "custom_components/meteoswiss/quality_scale.yaml"
)

# https://developers.home-assistant.io/docs/core/integration-quality-scale/rules
RULES = {
    "bronze": [
        "action-setup", "appropriate-polling", "brands", "common-modules",
        "config-flow-test-coverage", "config-flow", "dependency-transparency",
        "docs-actions", "docs-high-level-description",
        "docs-installation-instructions", "docs-removal-instructions",
        "entity-event-setup", "entity-unique-id", "has-entity-name",
        "runtime-data", "test-before-configure", "test-before-setup",
        "unique-config-entry",
    ],
    "silver": [
        "action-exceptions", "config-entry-unloading",
        "docs-configuration-parameters", "docs-installation-parameters",
        "entity-unavailable", "integration-owner", "log-when-unavailable",
        "parallel-updates", "reauthentication-flow", "test-coverage",
    ],
    "gold": [
        "devices", "diagnostics", "discovery-update-info", "discovery",
        "docs-data-update", "docs-examples", "docs-known-limitations",
        "docs-supported-devices", "docs-supported-functions",
        "docs-troubleshooting", "docs-use-cases", "dynamic-devices",
        "entity-category", "entity-device-class", "entity-disabled-by-default",
        "entity-translations", "exception-translations", "icon-translations",
        "reconfiguration-flow", "repair-issues", "stale-devices",
    ],
    "platinum": ["async-dependency", "inject-websession", "strict-typing"],
}  # fmt: skip


def _rules() -> dict[str, object]:
    return yaml.safe_load(QUALITY_SCALE.read_text())["rules"]  # type: ignore[no-any-return]


def test_every_rule_listed() -> None:
    expected = {rule for rules in RULES.values() for rule in rules}
    assert set(_rules()) == expected


def test_statuses_are_valid() -> None:
    for rule, value in _rules().items():
        if isinstance(value, dict):
            assert value["status"] in {"done", "todo", "exempt"}, rule
            if value["status"] != "done":
                assert value.get("comment"), f"{rule}: no reason given"
        else:
            assert value == "done", f"{rule}: give a reason why it is not done"
