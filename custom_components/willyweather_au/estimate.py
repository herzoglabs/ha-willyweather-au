"""Estimate monthly API usage from the polling options (for the options screen)."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from .const import (
    CONF_FORECAST_INTERVAL,
    CONF_INCLUDE_REGION_PRECIS,
    CONF_INCLUDE_WARNINGS,
    CONF_OBSERVATION_INTERVAL,
    CONF_QUIET_END,
    CONF_QUIET_HOURS,
    CONF_QUIET_START,
    CONF_WARNINGS_INTERVAL,
    DEFAULT_FORECAST_INTERVAL,
    DEFAULT_OBSERVATION_INTERVAL,
    DEFAULT_QUIET_END,
    DEFAULT_QUIET_HOURS,
    DEFAULT_QUIET_START,
    DEFAULT_WARNINGS_INTERVAL,
    QUIET_HOURS_MULTIPLIER,
)
from .coordinator import in_quiet_hours

PRICE_PER_1000_AUD = 0.20  # as published by WillyWeather; check your plan
DAYS_PER_MONTH = 30


def _requests_per_day(minutes: float, quiet: tuple[int, int] | None) -> float:
    """Polls per day for one data type, slowing by the quiet-hours multiplier."""
    total = 0.0
    for hour in range(24):
        slow = quiet is not None and in_quiet_hours(datetime(2000, 1, 1, hour), *quiet)
        interval = minutes * (QUIET_HOURS_MULTIPLIER if slow else 1)
        total += 60 / interval
    return total


def monthly_requests(options: Mapping[str, Any]) -> int:
    """Approximate API requests per month for the given options."""
    quiet = None
    if options.get(CONF_QUIET_HOURS, DEFAULT_QUIET_HOURS):
        quiet = (
            int(options.get(CONF_QUIET_START, DEFAULT_QUIET_START)),
            int(options.get(CONF_QUIET_END, DEFAULT_QUIET_END)),
        )
    per_day = _requests_per_day(
        float(options.get(CONF_OBSERVATION_INTERVAL, DEFAULT_OBSERVATION_INTERVAL)), quiet
    )
    forecast = _requests_per_day(
        float(options.get(CONF_FORECAST_INTERVAL, DEFAULT_FORECAST_INTERVAL)), quiet
    )
    per_day += forecast * (2 if options.get(CONF_INCLUDE_REGION_PRECIS, False) else 1)
    if options.get(CONF_INCLUDE_WARNINGS, True):
        per_day += _requests_per_day(
            float(options.get(CONF_WARNINGS_INTERVAL, DEFAULT_WARNINGS_INTERVAL)), None
        )
    return round(per_day * DAYS_PER_MONTH)


def describe(options: Mapping[str, Any]) -> str:
    """Human-readable estimate, e.g. '6,540 requests (about AUD $1.31)'."""
    count = monthly_requests(options)
    return f"{count:,} requests per month (about AUD ${count / 1000 * PRICE_PER_1000_AUD:.2f})"
