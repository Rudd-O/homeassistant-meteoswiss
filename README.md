# homeassistant-meteoswiss (forked)

This is the MeteoSwiss integration for Home Assistant.

## Features

* Weather entity with the current condition and daily and hourly
  forecasts for a Swiss postal code.
* Sensors with the latest measurements of a real-time weather station
  and, optionally, of a precipitation station closer to you, grouped
  into devices.  Names are translated into seven languages; entity IDs
  stay in English.
* Interactive setup that guesses the postal code and the closest
  stations from your location.
* Change the stations, postal code and names later (*Reconfigure*), and
  the update interval and the maximum age of measurements (*Configure*),
  without losing entity IDs or history.
* Shows outdated measurements as unavailable instead of as current, and
  keeps showing the forecast when only the measurements fail, and the
  other way around.
* Repair issues when a station is retired or a postal code has no
  forecast, and diagnostics for bug reports.
* Downloads each MeteoSwiss file once for all entries, to spare the
  free service.

Requires Home Assistant 2026.7 or newer.

## Installation

Home Assistant 2026.11 and newer install custom integrations with the
built-in Marketplace, which replaced HACS; use HACS on 2026.7 to 2026.10.

### With the Marketplace (Home Assistant 2026.11 and newer)

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Rudd-O&repository=homeassistant-meteoswiss&category=integration)

The button above does steps 1 to 3 for you.

1. Go to *Settings → Marketplace*.  Adding a repository needs a
   connection to GitHub; if the Marketplace asks for it, follow its
   prompt to sign in to GitHub.
2. Select *Add from link* (upper right).  Under *GitHub link*, enter
   `Rudd-O/homeassistant-meteoswiss` and select *Add*.  If you are asked
   for the type, choose *Integration* and select *Add* again.
3. Open the repository and select *Install*, then *Install* again in the
   dialog.  The Marketplace tells you that the repository was not
   reviewed by the Home Assistant project.
4. If Home Assistant needs a restart, a repair under *Settings → System →
   Repairs* asks for it.  Then set up the integration as described
   under [Setup](#setup).

Updates appear under *Settings → Updates*.  To also get pre-releases,
for instance to help test a new version: in *Settings → Devices &
services → Marketplace*, open the device of this repository, enable the
entity *Pre-release* and turn it on.

If you installed the integration with HACS, the Marketplace takes it
over when you update Home Assistant to 2026.11; it stays installed and
keeps getting updates.

### With HACS (Home Assistant 2026.7 to 2026.10)

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)

Add this integration as a custom repository to HACS.  If you use
HACS you already know the generic instructions on how to do this.
Here is how it looks like on the add custom repo screen:

![enter image description here](https://github.com/Rudd-O/homeassistant-meteoswiss/raw/master/docs/addcustomrepo.png)

Once added as a custom repository, add the integration to your
HACS setup:

![enter image description here](https://github.com/Rudd-O/homeassistant-meteoswiss/raw/master/docs/addrepository.png)

Once done you should see a pending restart box:

![enter image description here](https://github.com/Rudd-O/homeassistant-meteoswiss/raw/master/docs/pendingrestart.png)

Restart your Home Assistant:

![enter image description here](https://github.com/Rudd-O/homeassistant-meteoswiss/raw/master/docs/restart.png)

Now you are ready to add one or more instances of the integration.

### Manual installation

Copy the folder `custom_components/meteoswiss` of this repository into
the `custom_components` folder of your Home Assistant configuration
directory, and restart Home Assistant.  Home Assistant installs the
library the integration needs, `hamsclientfork`, at the next start.


### Coming from websylv's integration

*Only if you used websylv's "Meteo Swiss" integration, or a version of
this integration from before it had unique IDs.  To update a version
1.x, just install the new version: entity IDs and history are kept.*

* Uninstall the old integration.  In the Marketplace: open its
  repository, then the three-dots menu and *Uninstall*.  In HACS:
  * Go into the integration within the HACS integrations screen.
  * Click on the three dots menu at the upper right corner.
  * Select *Remove*.
* Remove the repository.  In the Marketplace: *Add from link*, then
  remove it under *Added from links*.  In HACS:
  * In the HACS integration screen, click the three dots menu.
  * Delete the integration from the *Custom repositories* dialog.
* Remove the config entry.
  * Write down the names you have given to your existing weather and
    sensor entities.
  * In the Devices & Services settings screen, locate the integration
    configuration entry, then click its three-dots menu.
  * Select *Delete*.
* Stop Home Assistant.
* Change into your Home Assistant configuration directory.
* Verify the folder `custom_components/meteo-swiss` is nonexistent
  under the Home Assistant configuration directory.  Note the dash!
* Start Home Assistant.
* Proceed with installation.
  * Once you get to the setup stage, when you are asked for the
    names of the weather and sensor entities, re-use the same
    names you used before.  Your statistics will then be preserved
    from the old entities managed by the old integration.

## Setup

- First make sure that your Home Assistant's basic setup (latitude, longitude)
  is correct.  This information is used to help you set up the weather station.
  If, however, it is not correct, you can still override it later.

- Get to the Home Asssistant settings screen:

![enter image description here](https://github.com/Rudd-O/homeassistant-meteoswiss/raw/master/docs/settings.png)
  
- Then click on "Devices & Services":

![enter image description here](https://github.com/Rudd-O/homeassistant-meteoswiss/raw/master/docs/devicesservices.png)

- Then add a new integration:

![enter image description here](https://github.com/Rudd-O/homeassistant-meteoswiss/raw/master/docs/add.png)
  
- Search for *MeteoSwiss* and then proceed:

![enter image description here](https://github.com/Rudd-O/homeassistant-meteoswiss/raw/master/docs/search.png)

- By default the integration will try to determine the best settings for you
  based on your Home zone latitude and longitude (which you can override):

![enter image description here](https://github.com/Rudd-O/homeassistant-meteoswiss/raw/master/docs/latitude.png)

- The next screen will ask you (with a good guess) about your postal code, and update interval.  This information
  will be used by the weather entity — and the name onscreen is what your weather entity will be named after.

![enter image description here](https://github.com/Rudd-O/homeassistant-meteoswiss/raw/master/docs/postalcode.png)

- Finally, you get to select the real-time weather station closest to you
  and name your location.  The three stations closest to the location of
  step 1 come first in each list, with their distance, and the closest one
  is preselected; the other stations follow by name.  When you reconfigure
  an entry, the distances are from its current station.  You can select no
  weather station if you so desire — useful if there is no real-time
  weather station near where you live — in which case the real-time sensor
  data is simply not provided as sensors.  You may also select a real-time
  precipitation station that is different from your weather station, to get
  rain information closer to where you are.

![enter image description here](https://github.com/Rudd-O/homeassistant-meteoswiss/raw/master/docs/weatherstation.png)

- Your task is done and your integration is working.

![enter image description here](https://github.com/Rudd-O/homeassistant-meteoswiss/raw/master/docs/addedandworking.png)

## Changing the settings

In *Settings → Devices & services → MeteoSwiss*, every entry has these
choices:

* **Configure** changes the update interval and the maximum age of
  measurements (see below).
* **Reconfigure** (in the three-dots menu) changes the postal code, the
  forecast name, the real-time stations and their names.  The entities
  keep their entity IDs and history and get their data from the new
  stations; the sensors of a station you deselect are removed.

You do not need to delete and re-add an entry to change it.

## Configuration reference

All settings are made in the user interface.  An entry is one forecast
with up to two real-time stations; add more entries for more places.
The same postal code with the same stations cannot be added twice.

### Settings of an entry

| Setting | Where | Default | Allowed values |
|---|---|---|---|
| Latitude, longitude | setup, step 1 | the home location of Home Assistant | −90 to 90, −180 to 180; only used to suggest the postal code and the closest stations, not stored |
| Postal code | setup, step 2; *Reconfigure* | guessed from the location with OpenStreetMap | a Swiss postal code, four digits |
| Forecast name | setup, step 2; *Reconfigure* | the address guessed from the location | not empty; names the weather entity and the forecast device |
| Update interval | setup, step 2; *Configure* | 5 minutes | at least 5 minutes |
| Real-time weather station | setup, step 3; *Reconfigure* | the closest weather station | a station of the list, or *No real-time weather station* |
| Real-time weather entity names | setup, step 3; *Reconfigure* | the name of the station | not empty when a station is chosen; names the station device and its sensors |
| Real-time precipitation station | setup, step 3; *Reconfigure* | the closest precipitation station | a station of the list, or *No real-time precipitation station* |
| Real-time precipitation entity names | setup, step 3; *Reconfigure* | the name of the station | not empty when a station is chosen |
| Maximum age of measurements | *Configure* | 60 minutes | 30 to 1440 minutes (one day) |

Entries set up by earlier versions with an update interval below five
minutes keep it until it is changed.

### Fixed values

| What | Value |
|---|---|
| Time a download may take | 10 seconds per request, 30 seconds per update |
| Forecast shown while it cannot be updated | up to 3 hours |
| Measurement files shared between entries | for 60 seconds |
| Station list kept | for one day |
| Station without data, or postal code without forecast, before a repair issue | 1 hour |

### YAML (deprecated)

A configuration in `configuration.yaml` is imported into an entry at
startup.  Accepted keys under `meteoswiss:`: `name` (required, used for
the forecast and the stations), `postcode` (required), `station`,
`precipitation_station`, `precipitation_name` and `update_interval` (in
minutes).  Use the user interface for new entries.

## Entities and devices

Every entry creates a *device* for the forecast and one for each
real-time station:

| Device | Entities |
|---|---|
| Forecast (named after the forecast name) | `weather.<forecast name>`: current condition, daily and hourly forecasts |
| Weather station (named after the real-time name) | 12 sensors: temperature, 10 minute rain, 10 minute sun, sun irradiation, humidity, dew point, wind direction, wind speed, wind speed max, pressure, pressure QFF, pressure QNH |
| Precipitation station | the same 12 sensors; stations of the precipitation network only measure rain, so their other 11 sensors are disabled when they are created (you can enable them) |

The entity IDs are in English whatever the language of Home Assistant,
e.g. `sensor.grenchen_temperature`; the names shown are translated.

## Data updates

The integration polls MeteoSwiss every five minutes, or at the
interval you configure.  The stations measure every ten minutes and
MeteoSwiss publishes the measurements some minutes later; the forecast
is updated by MeteoSwiss several times a day.  The interval is at least
five minutes: polling more often loads the free service without fresher
data.  Entries set up with a shorter interval by earlier versions keep it.

When MeteoSwiss cannot be reached at all, the entities become
unavailable, and one message is logged until the service is back.  When
only the forecast or only the measurements fail, the other keeps being
updated: the last forecast is shown for up to three hours, the last
measurements until they are older than the maximum age.
A sensor is also unavailable while its station does not report its
measurement (for instance sunshine at a precipitation station).

Measurements older than the maximum age, one hour unless you configure
between 30 minutes and a day, are not shown: the sensors become
unavailable and the weather entity shows the forecast without current
values.  This way a station that stops reporting, or data MeteoSwiss
stops updating, does not show its last value as current forever.

## Known limitations

* Forecasts exist only for Swiss postal codes; the forecast is the
  one MeteoSwiss provides for the area of the postal code.
* Only the automatic stations of MeteoSwiss are offered, not those of
  partner networks.
* If a station stops reporting for an hour, or a postal code has no
  forecast for an hour, a repair issue tells you to reconfigure the
  entry.

## Removal

1. Go to *Settings → Devices & services → MeteoSwiss*.
2. In the three-dots menu of each entry, choose *Delete*.
3. If you had configured MeteoSwiss in `configuration.yaml`, remove that
   configuration, or it will be imported again at the next start.
4. Optionally, uninstall the integration: in the Marketplace, open the
   repository, then the three-dots menu and *Uninstall* (with HACS, its
   *Remove*), and restart Home Assistant.

## How to create a sensor that has the weather forecast data

Here is a sample of a YAML-based trigger-powered template sensor that creates
three different sensors from the `weather.get_forecasts` action every fifteen
minutes.  From the
sample code below, you are to modify the `entity_id` to match your own weather
entity ID, then place the adjusted code within your Home Assistant's
`configuration.yaml` file (under `template:` as exemplified below), then
restart Home Assistant.

```yaml
# ...
template:
# ...
  - triggers:
      - trigger: time_pattern
        minutes: /15
    actions:
      - action: weather.get_forecasts
        data:
          type: daily
        target:
          entity_id: weather.meteoswiss
        response_variable: response_forecast_daily
    sensor:
      - name: Tomorrow Max Temp
        unique_id: d1b441ec-e9c6-43f8-a50a-c7c5c42c0ef5
        state: "{{ response_forecast_daily['weather.meteoswiss'].forecast[1].temperature }}"

      - name: Tomorrow Min Temp
        unique_id: b88a351c-8eb7-40ae-8a9e-dcfeaa224551
        state: "{{ response_forecast_daily['weather.meteoswiss'].forecast[1].templow }}"

      - name: Tomorrow Mean Temp
        unique_id: 6344f875-4569-4c3f-ad8d-ad6bccc5bc61
        state: "{{ ((response_forecast_daily['weather.meteoswiss'].forecast[1].temperature) + (response_forecast_daily['weather.meteoswiss'].forecast[1].templow)) /2}}"
```

You can also create a sensor that will have the list of hourly forecasts
as an attribute you can consult:

```yaml
# ...
template:
# ...
  - triggers:
      - trigger: state
        entity_id: weather.meteoswiss
      - trigger: homeassistant
        event: start
      - trigger: event
        event_type: event_template_reloaded
    actions:
      - action: weather.get_forecasts
        data:
          type: hourly
        target:
          entity_id: weather.meteoswiss
        response_variable: hourly
    sensor:
      - name: Hourly forecast
        unique_id: weather_forecast_hourly
        state: "{{ now().isoformat() }}"
        attributes:
          forecast: "{{ hourly['weather.meteoswiss'].forecast }}"
```

That one is very useful to retract awnings and other smart home activities.

## Troubleshooting
  
In case of problem with the integration, please open an issue on
[this repository](https://github.com/Rudd-O/homeassistant-meteoswiss)
explaining the issue and attaching the logs in debug mode.

Please attach the diagnostics of the entry: in *Settings → Devices &
services → MeteoSwiss*, choose *Download diagnostics* in the three-dots
menu of the entry.  Your postal code and the names you chose are
removed from them.

To obtain logs, activate the component debug log in your
`configuration.yaml`, and restart Home Assistant:

```YAML
logger:
  default: warning
  logs:
    # maybe more stuff here[...]
    hamsclientfork: debug
    custom_components.meteoswiss: debug
```

## Upgrade notes / known issues

* Version 1.5.0 groups the entities into devices (the forecast and each
  station) and translates their names, for instance "Grenchen
  temperature" or "Grenchen Temperatur".  Entity IDs, unique IDs, units
  and history stay the same, so automations and dashboards keep working.
  Settings can now be changed with *Configure* and *Reconfigure*; an
  update interval below five minutes can no longer be chosen, but an
  existing one is kept.

* It used to be mandatory to select a real-time weather station during setup.
  This step (the last setup step) is now optional — you can select no weather
  station if you so desire (tracked in
  [#6](https://github.com/Rudd-O/homeassistant-meteoswiss/issues/6)
  [#5](https://github.com/Rudd-O/homeassistant-meteoswiss/issues/5)).
* Users of older versions of this integration were not getting updates frequently
  enough.  This should be fixed in the latest versions, with the proviso that
  Home Assistant must be restarted after updating this integration.
* Users of older versions of this integration may experience a problem whereby
  the real-time weather sensors provided by the integration don't update,
  and errors on the log appear frequently regarding this issue.  This is caused
  by an older version of the code letting people configure precipitation stations
  as if they were weather stations.  This is no longer possible; if you
  have this issue, upgrade this integration and choose another station with
  *Reconfigure* — the erroneous station no longer appears as an option.
* When you upgrade from a version without unique IDs (before 1.0), a number
  of entities will be created, and a number of other entities will be
  orphaned.  Delete the existing integration, upgrade, restart Home
  Assistant, and re-add the integration.  This is a one-time thing.
* A configuration in `configuration.yaml` is imported into a config entry
  at startup, once, and raises a repair issue reminding you to remove it.
  YAML configuration is deprecated.

## Information sources

Data comes from the MeteoSwiss official data sources.
Forecasts are extracted from the MeteoSwiss API.
Current conditions are from official data files.

A primer on Swiss weather stations can be found at https://rudd-o.com/meteostations .
Information on the provided values is available at
[https://data.geo.admin.ch/ch.meteoschweiz.messwerte-aktuell/info/VQHA80_en.txt](https://data.geo.admin.ch/ch.meteoschweiz.messwerte-aktuell/info/VQHA80_en.txt).

### Privacy

This integration uses:

* https://nominatim.openstreetmap.org, only while you set up an entry,
  to guess your postal code from the latitude and longitude you confirm
* https://data.geo.admin.ch/ for the measurements of the stations and
  the station list
* https://app-prod-ws.meteoswiss-app.ch, the service of the MeteoSwiss
  app, for the forecast of your postal code

The diagnostics you download for a bug report leave out your postal code
and the names you chose.

## Origins of this work

This was forked from https://github.com/websylv/homeassistant-meteoswiss because
the original author is unresponsive and the original integration was
broken beyond fixing.  Use this in your Home Assistant by deleting
the original integration, then adding this repository in the
Marketplace (or HACS), and installing the integration from it.

### How to migrate away from websylv's integration

1. First remove any successfully-setup "Meteo Swiss" (note the space) integrations.
2. Uninstall the old integration in the Marketplace (or HACS).
3. Remove the YAML config you might have been using before.
4. Add this repository in the Marketplace (or HACS), then install the integration.  See above for installation instructions.
5. Restart Home Assistant.
6. Now you can add the integration in Devices & Settings.  See above for setup instructions.

## Development

The tests use
[pytest-homeassistant-custom-component](https://github.com/MatthewFlamm/pytest-homeassistant-custom-component)
and answers of the MeteoSwiss services recorded in `tests/fixtures`, so
they run offline.  With Python 3.14:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt mypy ruff
pip install hamsclientfork==0.3.0           # the requirement of manifest.json
pytest --cov=custom_components.meteoswiss   # CI requires 95% coverage
pytest -m live --live tests/test_live.py    # against the real services
ruff check . && ruff format --check . && mypy
```

`tests/test_compat.py` holds the entity IDs, names, units and states of
the released version, and upgrades a recorded installation of it; a
change that fails it would break existing installations.

Changes are listed in [CHANGELOG.md](CHANGELOG.md).  To release, set
`version` in `custom_components/meteoswiss/manifest.json`, add the
changes to the changelog and publish a GitHub release with the tag
`vX.Y.Z`; the Marketplace (and HACS) offers it to users.  Mark test
versions as *pre-release* on GitHub: only users who turned on
*Pre-release* for this repository get them.
