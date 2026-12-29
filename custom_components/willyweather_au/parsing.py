"""Pure helpers for reading WillyWeather payloads (no Home Assistant state)."""

from __future__ import annotations

from bisect import bisect_left
from datetime import UTC, datetime, tzinfo
from typing import Any

from homeassistant.util import dt as dt_util

from .conditions import condition_from_code


def get_tz(timezone_name: str | None) -> tzinfo:
    """Time zone of the location, falling back to Home Assistant's."""
    if timezone_name:
        tz = dt_util.get_time_zone(timezone_name)
        if tz:
            return tz
    return dt_util.get_default_time_zone()


def parse_local(value: Any, tz: tzinfo) -> datetime | None:
    """Parse a WillyWeather timestamp; naive values are in the location's zone."""
    if not isinstance(value, str):
        return None
    parsed = dt_util.parse_datetime(value)
    if parsed is None:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=tz)


def parse_utc(value: Any) -> datetime | None:
    """Parse a timestamp that the API reports in UTC (warnings)."""
    if not isinstance(value, str):
        return None
    parsed = dt_util.parse_datetime(value)
    if parsed is None:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def forecast_days(forecast: dict[str, Any] | None, kind: str) -> list[dict[str, Any]]:
    """The ``days`` list of one forecast type ([] if not present)."""
    if not forecast:
        return []
    # The API returns null (not a missing key) for types a location doesn't have.
    section = (forecast.get("forecasts") or {}).get(kind)
    days = section.get("days") if isinstance(section, dict) else None
    return days if isinstance(days, list) else []


def day_entries(forecast: dict[str, Any] | None, kind: str, day: int) -> list[dict[str, Any]]:
    """Entries for one forecast type on day index ``day``."""
    days = forecast_days(forecast, kind)
    if 0 <= day < len(days) and isinstance(days[day], dict):
        entries = days[day].get("entries")
        if isinstance(entries, list):
            return [e for e in entries if isinstance(e, dict)]
    return []


def first_entry(forecast: dict[str, Any] | None, kind: str, day: int = 0) -> dict[str, Any] | None:
    """First entry for ``kind`` on ``day``."""
    entries = day_entries(forecast, kind, day)
    return entries[0] if entries else None


def day_object(forecast: dict[str, Any] | None, kind: str, day: int) -> dict[str, Any] | None:
    """The whole day object (some types keep data beside ``entries``)."""
    days = forecast_days(forecast, kind)
    if 0 <= day < len(days) and isinstance(days[day], dict):
        return days[day]
    return None


def peak_wind(entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The wind entry with the highest speed."""
    measured = [e for e in entries if e.get("speed") is not None]
    return max(measured, key=lambda e: e["speed"], default=None)


def condition_for(entry: dict[str, Any] | None) -> str | None:
    """Home Assistant condition for a forecast entry (precisCode + overlay)."""
    if not entry:
        return None
    return condition_from_code(entry.get("precisCode"), entry.get("precisOverlayCode"))


class TimeSeries:
    """Entries of one forecast type, flattened and sorted by time for lookups."""

    def __init__(self, forecast: dict[str, Any] | None, kind: str, tz: tzinfo) -> None:
        items: list[tuple[datetime, dict[str, Any]]] = []
        for day in forecast_days(forecast, kind):
            for entry in (day.get("entries") or []) if isinstance(day, dict) else []:
                when = parse_local(entry.get("dateTime"), tz) if isinstance(entry, dict) else None
                if when:
                    items.append((when, entry))
        items.sort(key=lambda item: item[0])
        self._times = [t for t, _ in items]
        self._entries = [e for _, e in items]

    def __bool__(self) -> bool:
        return bool(self._times)

    def between(self, start: datetime, end: datetime) -> list[dict[str, Any]]:
        """Entries from ``start`` (inclusive) up to ``end`` (exclusive)."""
        lo = bisect_left(self._times, start)
        hi = bisect_left(self._times, end)
        return self._entries[lo:hi]

    def nearest(self, when: datetime, max_seconds: float) -> dict[str, Any] | None:
        """Closest entry to ``when`` within ``max_seconds``."""
        if not self._times:
            return None
        idx = bisect_left(self._times, when)
        best: tuple[float, int] | None = None
        for i in (idx - 1, idx):
            if 0 <= i < len(self._times):
                diff = abs((self._times[i] - when).total_seconds())
                if best is None or diff < best[0]:
                    best = (diff, i)
        if best and best[0] <= max_seconds:
            return self._entries[best[1]]
        return None


def entry_is_day(entry: dict[str, Any] | None) -> bool | None:
    """Day/night according to the API's own ``night`` flag on precis entries."""
    if entry is not None and isinstance(entry.get("night"), bool):
        return not entry["night"]
    return None


def is_daytime(forecast: dict[str, Any] | None, when: datetime, tz: tzinfo) -> bool | None:
    """Whether the sun is up at ``when`` according to the location's own data.

    Returns None when sunrise/sunset data for that date is unavailable.
    """
    local = when.astimezone(tz)
    for day in day_entries_all(forecast, "sunrisesunset"):
        rise = parse_local(day.get("riseDateTime"), tz)
        set_ = parse_local(day.get("setDateTime"), tz)
        if rise and set_ and rise.date() == local.date():
            return rise <= local < set_
    return None


def day_entries_all(forecast: dict[str, Any] | None, kind: str) -> list[dict[str, Any]]:
    """Every entry of a forecast type across all days."""
    out: list[dict[str, Any]] = []
    for day in forecast_days(forecast, kind):
        if isinstance(day, dict):
            out.extend(e for e in day.get("entries") or [] if isinstance(e, dict))
    return out


def next_event(
    forecast: dict[str, Any] | None,
    kind: str,
    tz: tzinfo,
    now: datetime,
    time_key: str,
    *,
    match: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """First entry whose ``time_key`` is after ``now`` (optionally filtered)."""
    best: tuple[datetime, dict[str, Any]] | None = None
    for entry in day_entries_all(forecast, kind):
        if match and any(entry.get(k) != v for k, v in match.items()):
            continue
        when = parse_local(entry.get(time_key), tz)
        if when and when > now and (best is None or when < best[0]):
            best = (when, entry)
    return best[1] if best else None


def current_entry(
    forecast: dict[str, Any] | None, kind: str, tz: tzinfo, now: datetime
) -> dict[str, Any] | None:
    """Entry in today's data closest to ``now`` (within 3 hours)."""
    return TimeSeries(forecast, kind, tz).nearest(now, 3 * 3600)
