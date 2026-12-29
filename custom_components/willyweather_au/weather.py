"""WillyWeather weather entity (daily, twice daily and hourly forecasts)."""

from __future__ import annotations

from datetime import datetime, timedelta, tzinfo
from typing import Any

from homeassistant.components.weather import (
    ATTR_CONDITION_CLEAR_NIGHT,
    ATTR_CONDITION_SUNNY,
    Forecast,
    WeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.const import (
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import (
    CONF_INCLUDE_UV,
    CONF_INCLUDE_WIND,
    DEFAULT_OPTIONAL,
)
from .coordinator import WillyWeatherConfigEntry
from .entity import WillyWeatherEntity
from .parsing import (
    TimeSeries,
    condition_for,
    day_entries,
    entry_is_day,
    first_entry,
    forecast_days,
    get_tz,
    is_daytime,
    parse_local,
    peak_wind,
)

PARALLEL_UPDATES = 0
MATCH_WINDOW = 6 * 3600  # seconds: periodic series (precis, rain) match the nearest period


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WillyWeatherConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the weather entity."""
    async_add_entities([WillyWeatherWeather(entry)])


def _flip_for_night(condition: str | None, daytime: bool | None) -> str | None:
    """WillyWeather says 'fine' day and night; show clear-night when the sun is down."""
    if condition == ATTR_CONDITION_SUNNY and daytime is False:
        return ATTR_CONDITION_CLEAR_NIGHT
    return condition


def _is_day(
    data: dict[str, Any], precis_entry: dict[str, Any] | None, when: datetime, tz: tzinfo
) -> bool | None:
    """Day or night at ``when``.

    The location's sunrise and sunset are exact for the hour in question. The
    API's ``night`` flag belongs to whichever precis entry is nearest, which can
    be hours away, so it is only the fallback.
    """
    daytime = is_daytime(data, when, tz)
    return entry_is_day(precis_entry) if daytime is None else daytime


class WillyWeatherWeather(WillyWeatherEntity, WeatherEntity):
    """Weather entity combining observations and forecasts."""

    _attr_name = None  # the entity takes the device (location) name
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_wind_speed_unit = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_DAILY
        | WeatherEntityFeature.FORECAST_TWICE_DAILY
        | WeatherEntityFeature.FORECAST_HOURLY
    )

    def __init__(self, entry: WillyWeatherConfigEntry) -> None:
        runtime = entry.runtime_data
        super().__init__(runtime.observations, entry, "weather")
        self._entry = entry
        self._observations = runtime.observations
        self._forecast = runtime.forecast

    # -- availability / updates --------------------------------------------
    @property
    def available(self) -> bool:
        """Available while either data source is fresh."""
        return self._observations.is_fresh or self._forecast.is_fresh

    async def async_added_to_hass(self) -> None:
        """Also follow the forecast coordinator; re-render at day/night changes."""
        await super().async_added_to_hass()
        self.async_on_remove(self._forecast.async_add_listener(self._handle_forecast_update))
        # Local timer only (no API call): swaps sunny <-> clear-night promptly.
        self.async_on_remove(
            async_track_time_interval(self.hass, self._handle_tick, timedelta(minutes=5))
        )

    @callback
    def _handle_forecast_update(self) -> None:
        self.async_write_ha_state()
        self.hass.async_create_task(self.async_update_listeners(None))

    @callback
    def _handle_tick(self, _now: datetime) -> None:
        self.async_write_ha_state()

    # -- helpers -------------------------------------------------------------
    def _options(self, key: str) -> bool:
        return bool(self._entry.options.get(key, DEFAULT_OPTIONAL[key]))

    @property
    def _fdata(self) -> dict[str, Any] | None:
        return self._forecast.data if self._forecast.is_fresh else None

    @property
    def _odata(self) -> dict[str, Any] | None:
        return self._observations.data if self._observations.is_fresh else None

    def _obs(self, *path: str) -> Any:
        value: Any = (self._odata or {}).get("observations")
        for key in path:
            value = value.get(key) if isinstance(value, dict) else None
        return value

    def _tz(self):
        data = self._fdata or {}
        return get_tz(data.get("timezone"))

    # -- current conditions ----------------------------------------------------
    @property
    def condition(self) -> str | None:
        data = self._fdata
        if not data:
            return None
        tz = self._tz()
        now = dt_util.now()
        entry = TimeSeries(data, "precis", tz).nearest(now, MATCH_WINDOW)
        if entry is None:
            entry = first_entry(data, "weather")
        condition = condition_for(entry)
        return _flip_for_night(condition, _is_day(data, entry, now, tz))

    @property
    def native_temperature(self) -> float | None:
        return self._obs("temperature", "temperature")

    @property
    def native_apparent_temperature(self) -> float | None:
        return self._obs("temperature", "apparentTemperature")

    @property
    def native_pressure(self) -> float | None:
        return self._obs("pressure", "pressure")

    @property
    def humidity(self) -> float | None:
        return self._obs("humidity", "percentage")

    @property
    def native_wind_speed(self) -> float | None:
        return self._obs("wind", "speed")

    @property
    def native_wind_gust_speed(self) -> float | None:
        return self._obs("wind", "gustSpeed")

    @property
    def wind_bearing(self) -> float | str | None:
        return self._obs("wind", "direction")

    @property
    def cloud_coverage(self) -> float | None:
        oktas = self._obs("cloud", "oktas")
        return None if oktas is None else oktas / 8 * 100

    @property
    def native_dew_point(self) -> float | None:
        return self._obs("dewPoint", "temperature")

    @property
    def uv_index(self) -> float | None:
        data = self._fdata
        if not data or not self._options(CONF_INCLUDE_UV):
            return None
        entry = TimeSeries(data, "uv", self._tz()).nearest(dt_util.now(), MATCH_WINDOW)
        return entry.get("index") if entry else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        data = self._fdata
        entry = first_entry(data, "weather") if data else None
        precis = entry.get("precis") if entry else None
        return {"precis": precis} if precis else None

    # -- forecasts -------------------------------------------------------------
    async def async_forecast_daily(self) -> list[Forecast] | None:
        data = self._fdata
        if not data:
            return None
        tz = self._tz()
        want_uv = self._options(CONF_INCLUDE_UV)
        want_wind = self._options(CONF_INCLUDE_WIND)
        out: list[Forecast] = []
        for idx in range(len(forecast_days(data, "weather"))):
            entry = first_entry(data, "weather", idx)
            when = parse_local(entry.get("dateTime"), tz) if entry else None
            if not entry or not when:
                continue
            item: Forecast = {
                "datetime": when.isoformat(),
                "temperature": entry.get("max"),
                "templow": entry.get("min"),
                "condition": condition_for(entry),
            }
            sun = first_entry(data, "sunrisesunset", idx)
            if sun:
                for src, dst in (("riseDateTime", "sunrise"), ("setDateTime", "sunset")):
                    parsed = parse_local(sun.get(src), tz)
                    if parsed:
                        item[dst] = parsed.isoformat()  # type: ignore[literal-required]
            rain = first_entry(data, "rainfall", idx)
            if rain:
                start, end = rain.get("startRange"), rain.get("endRange")
                if end is not None:
                    item["precipitation"] = end if start is None else (start + end) / 2
                if rain.get("probability") is not None:
                    item["precipitation_probability"] = rain["probability"]
            if want_wind:
                peak = peak_wind(day_entries(data, "wind", idx))
                if peak:
                    item["wind_speed"] = peak.get("speed")
                    item["wind_bearing"] = peak.get("direction")
            if want_uv:
                uv_day = next(iter(day_entries(data, "uv", idx)), None)
                if uv_day and uv_day.get("index") is not None:
                    item["uv_index"] = uv_day["index"]
            out.append(item)
        return out or None

    async def async_forecast_hourly(self) -> list[Forecast] | None:
        data = self._fdata
        if not data:
            return None
        tz = self._tz()
        temps = TimeSeries(data, "temperature", tz)
        if not temps:
            return None
        precis = TimeSeries(data, "precis", tz)
        wind = TimeSeries(data, "wind", tz) if self._options(CONF_INCLUDE_WIND) else None
        rain = TimeSeries(data, "rainfallprobability", tz)
        uv = TimeSeries(data, "uv", tz) if self._options(CONF_INCLUDE_UV) else None

        # Start from the current hour: the API's first day begins at midnight, and
        # cards that show the list from the top would otherwise start in the past.
        this_hour = dt_util.now().replace(minute=0, second=0, microsecond=0)
        out: list[Forecast] = []
        for day in forecast_days(data, "temperature"):
            for entry in day.get("entries") or []:
                when = parse_local(entry.get("dateTime"), tz)
                if not when or when < this_hour:
                    continue
                item: Forecast = {
                    "datetime": when.isoformat(),
                    "temperature": entry.get("temperature"),
                }
                match = precis.nearest(when, MATCH_WINDOW)
                condition = condition_for(match)
                if condition:
                    item["condition"] = _flip_for_night(condition, _is_day(data, match, when, tz))
                if wind and (w := wind.nearest(when, 1800)):
                    item["wind_speed"] = w.get("speed")
                    item["wind_bearing"] = w.get("direction")
                if (r := rain.nearest(when, MATCH_WINDOW)) and r.get("probability") is not None:
                    item["precipitation_probability"] = r["probability"]
                if uv and (u := uv.nearest(when, 1800)) and u.get("index") is not None:
                    item["uv_index"] = u["index"]
                out.append(item)
        return out or None

    async def async_forecast_twice_daily(self) -> list[Forecast] | None:
        """A daytime and a night period for each day.

        Day runs from sunrise to sunset and night from sunset to the next
        sunrise (06:00 and 18:00 when the location has no sun data). Periods
        that have already ended are left out. Everything comes from data the
        forecast update already fetched.
        """
        data = self._fdata
        if not data:
            return None
        tz = self._tz()
        now = dt_util.now()
        temps = TimeSeries(data, "temperature", tz)
        precis = TimeSeries(data, "precis", tz)
        rain = TimeSeries(data, "rainfallprobability", tz)
        wind = TimeSeries(data, "wind", tz) if self._options(CONF_INCLUDE_WIND) else None
        want_uv = self._options(CONF_INCLUDE_UV)

        days = forecast_days(data, "weather")
        rises: list[datetime | None] = []
        sets: list[datetime | None] = []
        starts: list[datetime | None] = []
        for idx in range(len(days)):
            entry = first_entry(data, "weather", idx)
            midnight = parse_local(entry.get("dateTime"), tz) if entry else None
            starts.append(midnight)
            sun = first_entry(data, "sunrisesunset", idx) or {}
            rise = parse_local(sun.get("riseDateTime"), tz)
            set_ = parse_local(sun.get("setDateTime"), tz)
            rises.append(rise or (midnight + timedelta(hours=6) if midnight else None))
            sets.append(set_ or (midnight + timedelta(hours=18) if midnight else None))

        out: list[Forecast] = []
        for idx, midnight in enumerate(starts):
            rise, set_ = rises[idx], sets[idx]
            if midnight is None or rise is None or set_ is None:
                continue
            next_rise = rises[idx + 1] if idx + 1 < len(rises) else None
            next_rise = next_rise or rise + timedelta(days=1)
            day = first_entry(data, "weather", idx) or {}
            for daytime, start, end in ((True, rise, set_), (False, set_, next_rise)):
                if end <= now:
                    continue  # that period is over
                out.append(
                    self._period_forecast(
                        data,
                        daytime,
                        start,
                        end,
                        day,
                        temps,
                        precis,
                        rain,
                        wind,
                        want_uv,
                        idx,
                    )
                )
        return out or None

    def _period_forecast(
        self,
        data: dict[str, Any],
        daytime: bool,
        start: datetime,
        end: datetime,
        day: dict[str, Any],
        temps: TimeSeries,
        precis: TimeSeries,
        rain: TimeSeries,
        wind: TimeSeries | None,
        want_uv: bool,
        idx: int,
    ) -> Forecast:
        """One day or night period."""
        item: Forecast = {"datetime": start.isoformat(), "is_daytime": daytime}
        values = [
            e["temperature"] for e in temps.between(start, end) if e.get("temperature") is not None
        ]
        if daytime:
            high = day.get("max")
            item["temperature"] = high if high is not None else (max(values) if values else None)
        else:
            low = min(values) if values else day.get("min")
            item["temperature"] = low
        middle = start + (end - start) / 2
        match = precis.nearest(middle, MATCH_WINDOW)
        condition = condition_for(match) or (condition_for(day) if daytime else None)
        if condition:
            item["condition"] = _flip_for_night(condition, daytime)
        probabilities = [
            r["probability"] for r in rain.between(start, end) if r.get("probability") is not None
        ]
        if probabilities:
            item["precipitation_probability"] = max(probabilities)
        if wind:
            peak = peak_wind(wind.between(start, end))
            if peak:
                item["wind_speed"] = peak.get("speed")
                item["wind_bearing"] = peak.get("direction")
        if want_uv and daytime:
            uv_day = next(iter(day_entries(data, "uv", idx)), None)
            if uv_day and uv_day.get("index") is not None:
                item["uv_index"] = uv_day["index"]
        return item
