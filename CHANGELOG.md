# Changelog

## 0.1.8
* Removed the code that converted entries from another WillyWeather integration. It could never run under this integration's own domain.

## 0.1.7
* UV index and UV alert no longer show "Unknown" after dark. WillyWeather only lists UV for daylight hours, so once the sun is down they show 0 and Low.
* Sensors for data your API key is not allowed to request (for example UV without the UV box ticked) now show "Unavailable" instead of "Unknown", so the two cases can be told apart.

## 0.1.6
* Fixed: saving the options form failed with "Unknown error occurred" on a running integration. The integration reloaded itself on an options change and so did Home Assistant's options flow, and Home Assistant rejects that combination. Only Home Assistant's reload is used now. There is a test that saves options on a running entry.

## 0.1.5
* UV forecast and sensors are now on by default. Your key needs the UV forecast box ticked, or the integration logs one warning and carries on without it.
* Cyclone / hurricane, tsunami and tornado warning sensors are no longer created by default. You can still turn them on in the options.
* Existing installs keep the options they already saved.

## 0.1.4
* New twice daily forecast: a daytime and a night period for each day, split at your suburb's sunrise and sunset. It uses the data already fetched, so it adds no API requests.

## 0.1.3
* The hourly forecast now starts at the current hour. Before, it started at midnight, so cards that list from the top showed hours that had already passed.
* Day and night icons in the hourly forecast use the location's sunrise and sunset for that hour, so an early morning hour no longer shows a sun.
* README: how the overnight slow-down works, and ways to keep the cost down.

## 0.1.2
* Warning sensors show "Active" and "None" instead of "Unsafe" and "Safe".
* Fixed the missing icon on the fog warning sensor.
* Wind speed and gust show whole km/h, and pressure shows one decimal place.

## 0.1.1
* Repository moved to the `herzoglabs` GitHub account. Links, code owner and licence line updated.
* CI runs gitleaks as a pinned, checksum-verified binary and Dependabot updates are grouped.
* Private vulnerability reporting is switched on, as SECURITY.md says.

## 0.1.0
First release.
* Integration domain is `willyweather_au`.
* README written for Home Assistant and HACS, with a clear note that the project is unofficial and unaffiliated.
* Icon, social image and README graphic (the README graphic is an illustration with made-up values).
* The icon ships in `brand/`, which Home Assistant 2026.3 and newer reads directly.
* Secret-safe API client; no redirects; bounded, strictly checked responses.
* Warnings: a failed request shows `unavailable`, never `off`; "Any warning" sensor; all of WillyWeather's warning classifications available.
* Location chosen by suburb or postcode; home coordinates never used.
* Independent polling per data type from 1 minute to once a day, overnight slow-down, backoff, stale-data handling, live cost estimate.
* Weather entity with daily and hourly forecasts; weather codes interpreted by rule from WillyWeather's documented list.
* Reauth, redacted diagnostics, tests, linting, type checks and security checks in CI.
