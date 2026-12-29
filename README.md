# WillyWeather for Home Assistant

A secure, maintained Home Assistant integration for [WillyWeather](https://www.willyweather.com.au/info/api.html)
(Australia). Works with the standard Home Assistant weather entity, so it is compatible with the built-in
weather cards and community weather cards.

> Not affiliated with WillyWeather. Weather data and the API belong to WillyWeather.

## Features
* **Weather entity** with current conditions plus **daily** and **hourly** forecasts
  (`weather.get_forecasts`), UV index when enabled, day/night-aware icons from the location's own sunrise/sunset.
* **Observation sensors**: temperature, apparent temperature, humidity, dew point, pressure, wind speed/gust/bearing/direction,
  cloud cover, rain (last hour, today, since 9am), Delta-T.
* **Forecast sensors**: summary, sunrise/sunset, moon phase/rise/set, optional tide, UV and swell sensors, optional extended text.
* **Per-day forecast sensors** (optional) for cards that read individual sensors (icon, summary, min/max, rain probability/range, ...).
* **Warning binary sensors**: "Any warning" plus one per WillyWeather warning classification you select (storm, flood, fire, heat, strong wind, frost, cold rain, snow, cyclone, tsunami, fog, dust/smoke, tornado, and the rest of WillyWeather's list).
* **Suburb/postcode location search** (e.g. `Example Town` or `3000`): no coordinates needed.
* **Configurable polling** for observations, forecasts and warnings, with optional slower overnight polling.

## You need your own API key
Every user supplies **their own** WillyWeather API key during setup. It is stored only in your Home Assistant config entry.
The WillyWeather API is a paid service (about AUD $0.20 per 1000 requests).

1. Register at <https://www.willyweather.com.au/info/api.html>.
2. When creating the key enable at least **Single Location** (search and weather), **Weather** (observations and forecasts)
   and **Warnings**. Optional: **Tides**, **Swell**, **UV**, **Wind** forecasts and **Region Precis** (extended text).
   If a key lacks an optional permission the integration logs one warning and carries on without it.

## Installation
**HACS (custom repository):** HACS > ⋮ > Custom repositories > add this repository URL, category *Integration* >
install **WillyWeather** > restart Home Assistant.
**Manual:** copy `custom_components/willyweather_au` into your Home Assistant `config/custom_components/` and restart.

Requires Home Assistant **2025.8** or newer.

## Setup
Settings > Devices & services > Add integration > **WillyWeather**.
1. Paste your API key and type a suburb or postcode.
2. If several locations match, choose one (e.g. *Example Town, VIC 3000*).
3. Open **Configure** on the integration to adjust options below.

Add the same integration again to monitor another location (each location uses the same or a different key).

## Options
| Option | Default | Notes |
|---|---|---|
| Observation interval | 10 min | 1 to 1440 min (1440 = once a day) |
| Forecast interval | 60 min | 1 to 1440 min |
| Warnings interval | 15 min | 1 to 1440 min; never slowed overnight |
| Slow down overnight | on, 21:00-07:00 | observations/forecast poll 3x slower in this window |
| Warning sensors / types | on / 14 common types | "Any warning" is always created when enabled |
| Wind, UV, Tides, Swell | wind on, others off | each needs the matching permission on your key |
| Extended forecast text | off | one extra request per forecast update |
| Per-day forecast sensors | 0 days | choose days (0-7) and which sensors |

The options screen shows a live estimate of monthly requests and cost for your settings (defaults: about 6,500 requests, about AUD $1.30).

## Entities and names
Entities use Home Assistant's standard naming: `weather.example_town`, `sensor.example_town_temperature`,
`binary_sensor.example_town_storm_warning`. Rename them in the UI if you like; unique IDs are stable.

## Warnings behave safely
`on` = a matching unexpired warning exists. `off` = the latest successful check found none.
`unavailable` = the data is missing or older than 3 poll intervals. A failed request is never shown as "off".
Last data is kept for up to 3 intervals during short outages. Attributes list active warnings and `last_successful_update`.

## Migrating from another WillyWeather integration
If Home Assistant already holds a WillyWeather entry that stores a `station_id`, it is converted automatically
(the station becomes the location). Entity names differ, so update dashboards and automations, and delete old
entities that remain "unavailable". Do not run two WillyWeather integrations at once.

## Security
See [SECURITY.md](SECURITY.md) and [docs/SECURITY-DESIGN.md](docs/SECURITY-DESIGN.md).

## Development
```bash
uv venv --python 3.13 .venv && uv pip install --python .venv/bin/python -r requirements_test.txt
.venv/bin/pytest -q && .venv/bin/ruff check . && .venv/bin/mypy custom_components && .venv/bin/bandit -r custom_components -c pyproject.toml
```
Tests use recorded-style fake responses; no API key or network is needed.

## Licence
MIT, see [LICENSE](LICENSE).
