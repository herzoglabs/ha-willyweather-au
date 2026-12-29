"""Data update coordinators for WillyWeather.

There is one coordinator per kind of data so each can poll on its own schedule
and fail on its own: a warnings outage must not take the weather offline, and a
forecast outage must not hide warnings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    WillyWeatherAccessError,
    WillyWeatherAuthError,
    WillyWeatherClient,
    WillyWeatherError,
    WillyWeatherInvalidParametersError,
)
from .const import (
    CONF_FORECAST_INTERVAL,
    CONF_INCLUDE_REGION_PRECIS,
    CONF_LOCATION_ID,
    CONF_OBSERVATION_INTERVAL,
    CONF_QUIET_END,
    CONF_QUIET_HOURS,
    CONF_QUIET_START,
    CONF_WARNINGS_INTERVAL,
    CORE_FORECAST_TYPES,
    DEFAULT_FORECAST_INTERVAL,
    DEFAULT_OBSERVATION_INTERVAL,
    DEFAULT_OPTIONAL,
    DEFAULT_QUIET_END,
    DEFAULT_QUIET_HOURS,
    DEFAULT_QUIET_START,
    DEFAULT_WARNINGS_INTERVAL,
    DOMAIN,
    MAX_BACKOFF_MULTIPLIER,
    OPTIONAL_FORECAST_TYPES,
    QUIET_HOURS_MULTIPLIER,
    STALE_AFTER_INTERVALS,
)
from .redact import get_logger

_LOGGER = get_logger(__name__)


@dataclass
class WillyWeatherRuntimeData:
    """Everything a platform needs, stored on the config entry."""

    client: WillyWeatherClient
    observations: ObservationCoordinator
    forecast: ForecastCoordinator
    warnings: WarningsCoordinator | None
    # Unique IDs the platforms created; anything else in the registry is stale.
    expected_unique_ids: set[str] = field(default_factory=set)


type WillyWeatherConfigEntry = ConfigEntry[WillyWeatherRuntimeData]


def in_quiet_hours(now: datetime, start: int, end: int) -> bool:
    """Return True when ``now`` falls inside the (possibly overnight) window."""
    hour = now.hour
    if start == end:
        return False
    if start > end:
        return hour >= start or hour < end
    return start <= hour < end


class WillyWeatherCoordinator[T](DataUpdateCoordinator[T]):
    """Shared behaviour: own interval, backoff, quiet hours and staleness."""

    _interval_option: str
    _interval_default: int
    _slows_in_quiet_hours = False

    def __init__(
        self,
        hass: HomeAssistant,
        entry: WillyWeatherConfigEntry,
        client: WillyWeatherClient,
        name: str,
    ) -> None:
        self._entry = entry
        self.client = client
        self.location_id: int = entry.data[CONF_LOCATION_ID]
        self.last_success: datetime | None = None
        self._failures = 0
        self._stale_unsub: CALLBACK_TYPE | None = None
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {name}",
            config_entry=entry,
            update_interval=None,
        )
        self.update_interval = self._next_interval()
        entry.async_on_unload(self._cancel_stale_notice)

    # -- scheduling ---------------------------------------------------------
    @property
    def base_minutes(self) -> int:
        """Configured polling interval in minutes."""
        return int(self._entry.options.get(self._interval_option, self._interval_default))

    def _next_interval(self) -> timedelta:
        minutes = float(self.base_minutes)
        options = self._entry.options
        if self._slows_in_quiet_hours and options.get(CONF_QUIET_HOURS, DEFAULT_QUIET_HOURS):
            if in_quiet_hours(
                dt_util.now(),
                int(options.get(CONF_QUIET_START, DEFAULT_QUIET_START)),
                int(options.get(CONF_QUIET_END, DEFAULT_QUIET_END)),
            ):
                minutes *= QUIET_HOURS_MULTIPLIER
        minutes *= min(2**self._failures, MAX_BACKOFF_MULTIPLIER)
        return timedelta(minutes=minutes)

    @property
    def stale_after(self) -> timedelta:
        """Age after which cached data is no longer trustworthy."""
        return timedelta(minutes=self.base_minutes * STALE_AFTER_INTERVALS)

    @property
    def is_fresh(self) -> bool:
        """True if there is data and it is recent enough to show."""
        if self.data is None or self.last_success is None:
            return False
        if self.last_update_success:
            return True
        return dt_util.utcnow() - self.last_success < self.stale_after

    # -- update -------------------------------------------------------------
    async def _async_update_data(self) -> T:
        try:
            data = await self._fetch()
        except WillyWeatherAuthError:
            raise ConfigEntryAuthFailed("API key rejected") from None
        except WillyWeatherError as err:
            self._failures += 1
            self.update_interval = self._next_interval()
            raise UpdateFailed(str(err)) from None
        self._failures = 0
        self.last_success = dt_util.utcnow()
        self.update_interval = self._next_interval()
        self._schedule_stale_notice()
        return data

    async def _fetch(self) -> T:
        raise NotImplementedError

    def _schedule_stale_notice(self) -> None:
        """Re-render entities when data ages out, even if polling keeps failing."""
        if self._stale_unsub:
            self._stale_unsub()

        @callback
        def _notify(_now: datetime) -> None:
            self._stale_unsub = None
            self.async_update_listeners()

        self._stale_unsub = async_call_later(
            self.hass, self.stale_after.total_seconds() + 1, _notify
        )

    @callback
    def _cancel_stale_notice(self) -> None:
        if self._stale_unsub:
            self._stale_unsub()
            self._stale_unsub = None


class ObservationCoordinator(WillyWeatherCoordinator[dict[str, Any]]):
    """Current observations."""

    _interval_option = CONF_OBSERVATION_INTERVAL
    _interval_default = DEFAULT_OBSERVATION_INTERVAL
    _slows_in_quiet_hours = True

    def __init__(self, hass, entry, client) -> None:
        super().__init__(hass, entry, client, "observations")

    async def _fetch(self) -> dict[str, Any]:
        return await self.client.async_get_observations(self.location_id)


class ForecastCoordinator(WillyWeatherCoordinator[dict[str, Any]]):
    """Forecasts (and optionally the regional forecast text)."""

    _interval_option = CONF_FORECAST_INTERVAL
    _interval_default = DEFAULT_FORECAST_INTERVAL
    _slows_in_quiet_hours = True

    def __init__(self, hass, entry, client) -> None:
        super().__init__(hass, entry, client, "forecast")
        # Forecast types the API key is not allowed to request. Remembered so a
        # restricted key does not cause a failing request on every poll.
        self.denied_types: set[str] = set()
        self._region_precis: dict[str, Any] | None = None

    def _requested_types(self) -> list[str]:
        options = self._entry.options
        types = list(CORE_FORECAST_TYPES)
        for option, forecast_type in OPTIONAL_FORECAST_TYPES.items():
            if options.get(option, DEFAULT_OPTIONAL[option]):
                types.append(forecast_type)
        return [t for t in types if t not in self.denied_types]

    async def _fetch(self) -> dict[str, Any]:
        types = self._requested_types()
        try:
            result = await self.client.async_get_forecasts(self.location_id, types)
        except (WillyWeatherInvalidParametersError, WillyWeatherAccessError):
            optional = [t for t in types if t not in CORE_FORECAST_TYPES]
            if not optional:
                raise
            # Probe each optional type alone (once) so one missing permission
            # does not cost the user the others.
            for forecast_type in optional:
                try:
                    await self.client.async_get_forecasts(self.location_id, [forecast_type], days=1)
                except (WillyWeatherInvalidParametersError, WillyWeatherAccessError):
                    self.denied_types.add(forecast_type)
            if not self.denied_types:
                raise
            _LOGGER.warning(
                "Your WillyWeather API key is not enabled for these forecast "
                "types: %s. Continuing without them; enable them on your key "
                "or turn the options off",
                ", ".join(sorted(self.denied_types)),
            )
            result = await self.client.async_get_forecasts(
                self.location_id, self._requested_types()
            )

        if self._entry.options.get(CONF_INCLUDE_REGION_PRECIS, False):
            await self._refresh_region_precis()
        else:
            self._region_precis = None
        result["region_precis"] = self._region_precis
        result["timezone"] = result["location"].get("timeZone") or result["location"].get(
            "timezone"
        )
        return result

    async def _refresh_region_precis(self) -> None:
        """Best effort: a failure here keeps the previous text, never fails the poll."""
        try:
            self._region_precis = await self.client.async_get_region_precis(
                self.location_id, dt_util.now().strftime("%Y-%m-%d")
            )
        except WillyWeatherAuthError:
            raise
        except WillyWeatherAccessError:
            _LOGGER.warning(
                "API key is not enabled for Region Precis; extended forecast text is unavailable"
            )
        except WillyWeatherError as err:
            _LOGGER.debug("Region precis unavailable: %s", err)


class WarningsCoordinator(WillyWeatherCoordinator[dict[str, Any]]):
    """Active warnings. Failures raise; they are never reported as 'no warnings'."""

    _interval_option = CONF_WARNINGS_INTERVAL
    _interval_default = DEFAULT_WARNINGS_INTERVAL
    _slows_in_quiet_hours = False  # safety data keeps its normal cadence at night

    def __init__(self, hass, entry, client) -> None:
        super().__init__(hass, entry, client, "warnings")

    _access_logged = False

    async def _fetch(self) -> dict[str, Any]:
        try:
            warnings = await self.client.async_get_warnings(self.location_id)
        except WillyWeatherAccessError:
            if not self._access_logged:
                self._access_logged = True
                _LOGGER.warning(
                    "Your WillyWeather API key is not enabled for Warnings. "
                    "Enable it on your key, or turn warning sensors off"
                )
            raise
        return {"warnings": warnings}
