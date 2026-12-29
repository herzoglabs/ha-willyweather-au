<p align="center">
  <img src="docs/images/logo.svg" alt="WillyWeather for Home Assistant logo" width="120">
</p>

<h1 align="center">WillyWeather for Home Assistant</h1>

<p align="center"><b>Australian weather in Home Assistant.</b> Current conditions, hourly and daily forecasts,
individual sensors and weather warnings from WillyWeather, using your own API key.</p>

<p align="center">
  <a href="https://github.com/herzoglabs/ha-willyweather-au/actions/workflows/ci.yml"><img src="https://github.com/herzoglabs/ha-willyweather-au/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/herzoglabs/ha-willyweather-au/releases/latest"><img src="https://img.shields.io/github/v/release/herzoglabs/ha-willyweather-au" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-blue.svg" alt="Licence: MIT"></a>
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-Custom-orange.svg" alt="HACS: Custom repository"></a>
</p>

> **This is an unofficial integration.** It is not made, owned, endorsed or supported by WillyWeather, and the
> author has no connection with WillyWeather. WillyWeather and its name, data and API belong to their owners.
> This project is only a connector: it sends requests to the WillyWeather API with **your** API key, under
> **your** WillyWeather account and terms, and passes the answers to Home Assistant. Problems with the data or
> your account are for WillyWeather. Problems with the integration go [here](https://github.com/herzoglabs/ha-willyweather-au/issues/new/choose).

This integration connects Home Assistant to the [WillyWeather API](https://www.willyweather.com.au/api/docs/index.html).
It gives you a standard weather entity, so the built-in weather cards and community weather cards work with it,
plus separate sensors for the things you want to read or automate on, and binary sensors for weather warnings.

**Good for you if** you live in Australia, want local observations and warnings in Home Assistant, and want to
control how often it asks WillyWeather, because the API is paid by the request.

<p align="center">
  <img src="docs/images/hero.png" alt="An illustration of the integration's data: a weather card with 24 degrees, partly cloudy and a five day forecast, next to a list of sensors for temperature, humidity, wind gust, rain, UV and two warning sensors. The values are made up." width="100%">
</p>

> **Status: early release (0.1.0).** The automated tests cover the API client, setup, options, the weather entity
> and the warning logic, and a real WillyWeather key was used to check the response formats. It has not had a long
> run on a live Home Assistant yet. Expect rough edges and please report them.

## What it is, and is not

- It is a read-only connector. It only reads weather data. It never changes anything at WillyWeather.
- It needs **your own** WillyWeather API key. No key is built in, shared or sent anywhere except to WillyWeather.
- It creates one device per location, with a weather entity, sensors and warning binary sensors.
- It adds no helpers, automations or scripts, and it installs no extra Python packages.

## Features

- **Weather entity** with current conditions, plus **daily**, **twice daily** (a day and a night period) and
  **hourly** forecasts through `weather.get_forecasts`. Icons switch between day and night using the location's own sunrise and sunset.
- **Observation sensors:** temperature, apparent temperature, humidity, dew point, pressure, wind speed, gust,
  bearing and direction, cloud cover, rain (last hour, today, since 9 am) and Delta-T.
- **Forecast sensors:** summary, sunrise and sunset, moon phase, moonrise and moonset, plus UV (on by default). Tide,
  swell and extended forecast text are optional.
- **Per-day forecast sensors (optional)** for dashboard cards that read individual sensors: icon, summary,
  minimum and maximum, and rain chance and range.
- **Warning binary sensors.** One "Any warning" sensor, plus one for each WillyWeather warning type you choose
  (storm, flood, fire, heat, strong wind, frost, and the rest of WillyWeather's list). Each one lists the active
  warnings in its attributes.
- **Location search by suburb or postcode.** No coordinates to look up or enter.
- **You set the polling.** Choose how often observations, forecasts and warnings update, from every minute to
  once a day, with optional slower polling overnight. The options screen shows an estimate of your monthly
  requests and cost as you change the settings.

## Warnings are never guessed

A failed request is never shown as "no warnings". Each warning sensor has three states:

- **On:** a matching warning is active and has not expired.
- **Off:** the latest successful check found none.
- **Unavailable:** the last check failed, or the data is more than three update intervals old.

During a short outage the last good data is kept for up to three intervals, then the sensors go unavailable
instead of showing something that may be wrong.

## Requirements

- Home Assistant **2025.8** or newer.
- A WillyWeather API key (see below). WillyWeather covers Australia, so this integration is for Australian
  locations.
- HACS, if you want to install and update it that way. It is not required.

## Getting an API key

The API is a paid service from WillyWeather. When you create or edit a key, WillyWeather's page shows the cost per
request as you tick options. It was about AUD $0.13 to $0.20 per 1,000 requests at the time of writing, depending on
what you enable, and the page also noted that the first 5,000 requests are free. Check their site for current
pricing and for how the free allowance is counted.

1. Register at [WillyWeather's API page](https://www.willyweather.com.au/info/api.html) and create a key.
2. Tick the options in the checklist below, then click **Update**.
3. Copy the key. You paste it into Home Assistant during setup.

### Key options checklist

These are the boxes on WillyWeather's key page. The ticked ones are what the integration needs for its default
setup.

**Number of locations**

- [x] **Single Location** is enough for one location. Choose **Ten Locations** if you want to add more than one.

**Weather**

- [x] **Observational** for the current conditions sensors.
- [ ] Summaries (not used).
- [ ] **Region Precis**, only if you turn on the extended forecast text option.
- [x] **Forecasts**, with these sub-items ticked:
  - [x] Weather
  - [x] Precis
  - [x] Temperature
  - [x] Rainfall
  - [x] Rainfall Probability
  - [x] Sun
  - [x] Moon Phases
  - [x] Wind (used by default for wind in the forecast)
  - [x] **UV** (on by default, because UV matters in Australia). Turn the option off if you don't want it.
  - [ ] **Tides**, only if you turn on the tide option.
  - [ ] **Swell**, **Swell-Height** and **Swell-Period**, only if you turn on the swell option.
- [ ] Forecast Graphs, Observational Graphs, Weather Station and Maps (not used).

**Other**

- [x] **Warnings** for the warning sensors.
- Search and Info are always on, and the integration needs both.

If a box is missing for something you switch on later, the integration logs one warning naming what it could not
get, and carries on without it. Tick the box on WillyWeather's page, then reload the integration (or restart Home Assistant) so it checks again.

Ticking fewer boxes also lowers the cost per request on WillyWeather's page.

Your key is stored only in your Home Assistant configuration. It is never written to the logs or to the
diagnostics download.

## Installation

### HACS

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=herzoglabs&repository=ha-willyweather-au&category=integration)

Use the badge above, or add it by hand as a custom repository:

1. In HACS, open the three-dot menu and choose **Custom repositories**.
2. Add `https://github.com/herzoglabs/ha-willyweather-au` with the type **Integration**.
3. Find **WillyWeather** in HACS and download it.
4. Restart Home Assistant.

### Manual

1. Download the [latest release](https://github.com/herzoglabs/ha-willyweather-au/releases/latest).
2. Copy the `custom_components/willyweather_au` folder into your Home Assistant `config/custom_components/` folder.
3. Restart Home Assistant.

## Setup

[![Open your Home Assistant instance and start setting up this integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=willyweather_au)

Go to **Settings, Devices & services, Add integration** and search for **WillyWeather**.

1. Paste your API key and type a suburb or postcode.
2. If more than one location matches, pick yours from the list.
3. Open **Configure** on the integration to change the options below.

To watch another location, add the integration again. Each location can use the same key or a different one.

## Options

| Option | Default | Notes |
|---|---|---|
| Observation interval | 10 min | 1 to 1440 min. 1440 is once a day. |
| Forecast interval | 60 min | 1 to 1440 min. |
| Warnings interval | 15 min | 1 to 1440 min. Never slowed overnight. |
| Slow down overnight | On, 21:00 to 07:00 | Observations and forecasts poll three times slower in this window. |
| Warning sensors and types | On, 11 common types | "Any warning" is created whenever warning sensors are on. |
| Wind, UV, tides, swell | Wind and UV on, the others off | Each one needs the matching permission on your key. |
| Extended forecast text | Off | One extra request for each forecast update. |
| Per-day forecast sensors | 0 days | Choose 0 to 7 days and which sensors. |

With the defaults the estimate is about 6,500 requests a month, or about AUD $1.30 at the top rate of $0.20 per 1,000. The options screen shows a
live estimate for your own settings before you save, so you can try values and watch the number change.

### Slowing down overnight

Nobody looks at the weather at 3 am, so by default the integration polls observations and forecasts **three
times slower** between 21:00 and 07:00. Observations every 10 minutes become every 30 minutes, and forecasts every
hour become every 3 hours. That saves about a quarter of the observation and forecast requests.

Warnings are never slowed down. A fire or storm warning can be issued at any hour, and a warning sensor should
not be the thing that is late. You can turn the slow-down off, or change the start and end hours, in the options.

### Keeping the cost down

Warnings are the biggest part of the default bill, because they are checked every 15 minutes, all day and night.
Observations come next. Forecasts barely register, since they change slowly. So the most useful savings come from
the warnings and observation intervals.

These figures use the overnight slow-down and WillyWeather's published price of about AUD $0.20 per 1,000
requests, over a 30 day month. The options screen uses the same top rate, so your real bill can be lower, especially if WillyWeather's free allowance applies to you. Your own estimate on the options screen is the number to compare against.

| Setup | Observations | Forecasts | Warnings | Requests a month | About |
|---|---|---|---|---|---|
| Default | 10 min | 1 hour | 15 min | 6,500 | $1.30 |
| Balanced | 15 min | 2 hours | 15 min | 5,200 | $1.04 |
| Economy | 30 min | 3 hours | 30 min | 2,650 | $0.53 |
| Minimal | 1 hour | 6 hours | 1 hour | 1,300 | $0.27 |
| Economy, no warning sensors | 30 min | 3 hours | off | 1,200 | $0.24 |

Other ways to spend less:

- Leave the optional extras off unless you use them. Extended forecast text adds a request to every forecast
  update, and tides, UV and swell add data to the forecast request.
- Add only the locations you need. Each location is polled separately, so two locations cost about twice as much.
- If you only want a daily forecast on a dashboard, a forecast interval of 3 to 6 hours is plenty.
- If you rely on warnings for something important, keep the warnings interval short and save elsewhere.

Going the other way costs a lot more. Polling everything every minute is about 130,000 requests a month, or
roughly AUD $26 for one location.

## Entity names

Entities use Home Assistant's standard naming, so a location called Example Town gives you
`weather.example_town`, `sensor.example_town_temperature` and `binary_sensor.example_town_storm_warning`.
You can rename them in the UI. The unique IDs stay the same, so renaming is safe.

## Using it with dashboard cards

The weather entity works with the built-in weather cards and with community weather cards that read a standard
`weather` entity. For cards that want individual sensors, turn on the per-day forecast sensors in the options.

## Troubleshooting

| What you see | Try |
|---|---|
| "The API key is wrong or not enabled" during setup | Check the key, and check your WillyWeather billing. A key with no billing set up is rejected. |
| "This API key is not enabled for location search" | In your WillyWeather API settings, enable **Single Location** for the key. |
| No locations found | Try the postcode, or just the suburb name without the state. |
| Warning sensors are unavailable | The Warnings permission is missing on your key, or the last checks failed. Look in the Home Assistant log. |
| Tide, UV or swell sensors are missing | The option is off, or your key does not have that permission. The log says which. |
| "Re-authenticate" appears | WillyWeather rejected the key. Open the notification and enter a valid one. |
| Costs are higher than expected | Lengthen the intervals on the options screen and look at the estimate. |

To get more detail, turn on debug logging for `custom_components.willyweather_au`. The integration removes your
API key and the request addresses from its logs, but still read a log before you paste it anywhere.

## Privacy and security

- The only server this integration contacts is the WillyWeather API.
- Your API key and the exact location are never written to the logs or to the diagnostics download.
- It has no third-party Python dependencies.
- Redirects are not followed, requests time out, and response sizes are capped.

The details are in [SECURITY.md](SECURITY.md) and [docs/SECURITY-DESIGN.md](docs/SECURITY-DESIGN.md). To report a
vulnerability, please follow SECURITY.md and do not open a public issue.

## Coming from another WillyWeather integration

Entries from another integration are not imported. Add this one from scratch, update your dashboards and
automations to the new entity names, and delete the old entities. Do not run two WillyWeather integrations at the
same time, because they will both spend your API quota.

## Removing it

Remove the integration from **Settings, Devices & services**, then uninstall it in HACS or delete the folder.
Nothing else is left behind in Home Assistant. You may also want to delete the API key in your WillyWeather
account if you no longer need it.

## Development

```bash
uv venv --python 3.13 .venv && uv pip install --python .venv/bin/python -r requirements_test.txt
.venv/bin/pytest -q && .venv/bin/ruff check . && .venv/bin/mypy custom_components && .venv/bin/bandit -r custom_components -c pyproject.toml
```

The tests use made-up API responses. They need no API key and no network. Contributions are welcome through
pull requests.

## Frequently asked questions

**Is this made by WillyWeather?** No. It is an independent project. See the note at the top of this page.

**Does it work outside Australia?** No. WillyWeather covers Australian locations.

**Do I have to pay?** The integration is free. The WillyWeather API charges by the request, and that charge is
between you and WillyWeather.

**Can I use one key for several locations?** Yes. Add the integration once for each location.

**Why are my warning sensors unavailable and not off?** Because the integration could not confirm there were no
warnings. Off only ever means a successful check found none.

## Credits and licence

Weather data comes from [WillyWeather](https://www.willyweather.com.au) through its public API, under your own
account and its terms. This project is independent and is not affiliated with or endorsed by WillyWeather or the
Home Assistant project. The icon and graphics in this repository were made for this project and are covered by the
same licence.

[MIT](LICENSE)
