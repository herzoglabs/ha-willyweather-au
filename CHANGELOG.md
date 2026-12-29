# Changelog

## 0.1.0 (pre-release)
First release.
* Secret-safe API client; no redirects; bounded, strictly checked responses.
* Warnings: a failed request shows `unavailable`, never `off`; "Any warning" sensor; all of WillyWeather's warning classifications available.
* Location chosen by suburb or postcode; home coordinates never used.
* Independent polling per data type from 1 minute to once a day, overnight slow-down, backoff, stale-data handling, live cost estimate.
* Weather entity with daily and hourly forecasts; weather codes interpreted by rule from WillyWeather's documented list.
* Reauth, redacted diagnostics, tests, linting, type checks and security checks in CI.
