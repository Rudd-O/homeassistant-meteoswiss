# Guide for contributors and coding agents

This file is for anyone changing this repository, people and AI agents
alike.  It states the rules of the project and the knowledge that is not
obvious from the code.  [CONTRIBUTING.md](CONTRIBUTING.md) explains the
setup and the commands step by step.

## What this is

A Home Assistant custom integration for the public data of MeteoSwiss:
a weather entity with the forecast of a Swiss postal code, and sensors
with the measurements of up to two real-time stations.  The MeteoSwiss
services are free; treat them with care.

The data comes from the library
[hamsclientfork](https://github.com/Rudd-O/hamsclientfork).  Change the
library when the problem is in fetching or parsing MeteoSwiss data, the
integration when it is in Home Assistant.  The manifest pins the library
with `==`; a release of the integration that needs new library code
waits until that library version is on PyPI.

| File | Role |
|---|---|
| `__init__.py` | setup, unload, migration of config entries, removal of stale devices and repair issues |
| `coordinator.py` | one update per entry: forecast and measurements, kept separately when one part fails; repair issues |
| `downloads.py` | downloads shared by all entries (measurement files, forecasts, station list), with time-to-live and no cached errors |
| `config_flow.py` | setup (3 steps), reconfiguration, options, YAML import |
| `sensor.py`, `weather.py`, `entity.py` | entities, their devices and identifiers |
| `diagnostics.py` | diagnostics with the postal code and names redacted |
| `quality_scale.yaml` | the status of every rule of the integration quality scale |
| `translations/*.json` | 7 languages; `en.json` is the source |

## Rules

1. **No breaking changes.**  Entity IDs, unique IDs, units, state classes
   and history of existing installations must stay.  `tests/test_compat.py`
   guards this with the released version's entities and a recorded
   installation, in metric and US customary units.  Never loosen it; add
   to it.
2. **Supported Home Assistant versions** are those from `hacs.json`
   (`homeassistant`) to the newest release.  Code must work on all of
   them.  When Home Assistant deprecates an API, use a way that works on
   the oldest and the newest version (for example, the integration builds
   device identifiers itself instead of reading `DeviceInfo`, which
   changed from a dict to a dataclass in 2026.12).
3. **One change per commit**, with a message that says what was wrong
   and why the change is right.  Every bug fix and feature comes with a
   test that fails without it; run that check before committing.
4. **Tests are quality assurance, not an obstacle.**  When a test fails,
   first find out whether the code or the test is wrong.  Change a test's
   expectation only when the expected behaviour changed on purpose, and
   say so in the commit message.  Never delete, skip or weaken a test to
   get a green run.
5. **Cover the edge cases**, not only the happy path.  For every change
   think about, and test where it applies:
   - missing, empty, `None` or `-` values; unknown codes; a station that
     stops reporting; a postal code without forecast;
   - network errors, HTTP errors, timeouts, answers in XML instead of
     JSON, and changed data formats;
   - only one of forecast and measurements failing; the first update
     failing; recovery after an outage;
   - limits of settings (just below, at and above them) and entries of
     older versions with values that are no longer allowed;
   - time: frozen time in tests, outdated data, data starting in the
     future, the hour in progress, local midnight and UTC;
   - several entries sharing downloads; reloads, reconfiguration and
     removal; upgrades from the released version;
   - other unit systems and languages.
6. **English only** in code, comments, docstrings, commit messages, the
   README and other documents.  User-facing texts go into
   `translations/en.json` and are translated into all languages of
   `translations/`; `tests/test_translations.py` checks keys and
   placeholders.
7. **Spare MeteoSwiss.**  Download what entries can share once
   (`downloads.py`); keep the minimum update interval of five minutes;
   download extra data only when it is shown.
8. **Quality scale.**  `quality_scale.yaml` lists every rule; a rule that
   is `todo` or `exempt` needs a comment with the reason
   (`tests/test_quality_scale.py`).  Keep it true when you change things.
9. **Documentation follows the code** in the same change: README
   (settings, defaults and limits, which `tests/test_docs.py` compares
   with the code), CHANGELOG.md, and this file when a rule or a piece of
   knowledge changes.
10. **Security and privacy.**  No secrets in the repository.  Diagnostics
    and logs must not contain the postal code or the names users chose
    beyond what Home Assistant already shows.  Validate user input in the
    flows.  All URLs use HTTPS.

## Knowledge about the MeteoSwiss services

- **Forecast** (`app-prod-ws.meteoswiss-app.ch/v2/forecast`): answers some
  requests with XML (`application/xhtml+xml`) instead of JSON, and caches
  answers per URL; a browser `Accept` header gets XML.  The library asks
  for JSON and reads XML answers, which hold the same data.
- **Detailed forecast** (`v2/plzDetail`): three-hour weather symbols and
  the probability of precipitation.  The symbols start at `graph.start`
  (local midnight), not at `startLowResolution`; night symbols (1xx)
  fall on night hours.  Downloaded only for hourly forecasts.
- **Measurements** (`data.geo.admin.ch`, `VQHA80.csv` weather network,
  `VQHA98.csv` precipitation network): one file for all stations, updated
  every ten minutes.  Each row carries the time of the measurement (UTC).
  Stations of the precipitation network only measure rain.
- **Station list** (`ch.meteoschweiz.messnetz-automatisch_fr.csv`):
  column names in French; station types decide which list a station is
  offered in.
- Record new test data from the real services into `tests/fixtures`
  (with the time of recording); do not invent answers.  To compare two
  formats, record them at the same time, with a different URL each.

## Testing

- `pytest` runs offline against recorded answers (`tests/conftest.py`,
  fixture `meteoswiss_api`).  Coverage must stay above 95 %.
- `pytest -m live --live tests/test_live.py` runs the setup flow against
  the real services for five places.  Run it after changes to downloads
  or parsing.
- `ruff check .`, `ruff format --check .` and `mypy` (strict) must pass.
- `pytest-homeassistant-custom-component` may lag behind the newest Home
  Assistant.  Then check changes that depend on the Home Assistant version
  directly against the newest release, as described in CONTRIBUTING.md.
- Before a pull request, test a build in a real Home Assistant
  (CONTRIBUTING.md, "Test builds").

## References

- [Integration quality scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/)
  and its rules
- [Home Assistant developer documentation](https://developers.home-assistant.io/)
- [Marketplace documentation](https://contributors.home-assistant.io/marketplace/)
  (repository structure, releases, validation)
- The `ha-integration-dev` skill of
  [aurora-smart-home](https://github.com/tonylofgren/aurora-smart-home)
  as a checklist; the rules of this file take precedence.
