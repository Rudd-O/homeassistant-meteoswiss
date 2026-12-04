# Changelog

## Unreleased

- Hourly forecasts have a condition, so cards show their symbols, and the
  probability of precipitation, both for each three hours.  They come
  from the detailed forecast of the MeteoSwiss app, which is only
  downloaded when an hourly forecast is shown, and kept for 30 minutes.
  Requires hamsclientfork 0.4.0.

## 1.5.0

Existing installations keep their entity IDs, unique IDs, units and
history.  Requires hamsclientfork 0.3.0, which Home Assistant installs.

### New
- Entities are grouped into devices: the forecast and each station.
  Their names are translated into seven languages; entity IDs stay in
  English.
- *Configure*: the update interval and the maximum age of measurements.
- *Reconfigure*: the postal code, the stations and their names, keeping
  entity IDs and history.  Devices of stations no longer used are removed.
- Diagnostics, with the postal code and the chosen names left out.
- Device classes for dew point, wind speed, gusts and sunshine.

### Changed
- Measurements older than the maximum age (one hour by default) are shown
  as unavailable instead of as current.
- When only the forecast or only the measurements fail, the other is
  still updated; the last forecast is shown for up to three hours.
- MeteoSwiss files are downloaded once for all entries, the station list
  once a day.
- The update interval is at least five minutes; existing entries keep a
  shorter one.
- New entries with a station of the precipitation network get the
  sensors it cannot provide disabled.
- Repair issues point to *Reconfigure* and disappear once repaired.
- The integration uses the asyncio client of hamsclientfork with Home
  Assistant's web session instead of blocking calls.

### Fixed
- The forecast failed with `JSONDecodeError` when MeteoSwiss answered
  with XML instead of JSON; hamsclientfork 0.3.0 reads either.
- Setup flow: errors that were not shown or not translated, crashes with
  a precipitation station but no weather station or without any weather
  station, the "no station" option of the precipitation list, and a clean
  abort when MeteoSwiss is unreachable or its data changed.
- Importing the YAML configuration.
- Repair issues for silent stations and postal codes were never raised.
- Unknown weather codes, an outdated hourly forecast, and an hourly
  forecast starting in the future.
- Setting up the same forecast and stations twice is prevented.
- Translations: the Romansh station field, the latitude and longitude
  messages, and line breaks shown as `\n` in French, Italian and
  Norwegian.
- `async_timeout`, no longer installed with Home Assistant, is replaced
  by `asyncio.timeout`.
- Home Assistant 2026.12 warned that the integration reads device infos
  as dicts, which stops working in 2027.12; it no longer reads them.
