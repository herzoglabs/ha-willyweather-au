"""WillyWeather sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import (
    CONF_FORECAST_SENSOR_DAYS,
    CONF_FORECAST_SENSORS,
    CONF_INCLUDE_REGION_PRECIS,
    CONF_INCLUDE_SWELL,
    CONF_INCLUDE_TIDES,
    CONF_INCLUDE_UV,
    DEFAULT_FORECAST_SENSOR_DAYS,
    DEFAULT_FORECAST_SENSORS,
    DEFAULT_OPTIONAL,
    FORECAST_SENSOR_LABELS,
    FORECAST_SENSOR_REQUIRES,
    OPTIONAL_FORECAST_TYPES,
)
from .coordinator import WillyWeatherConfigEntry, WillyWeatherCoordinator
from .entity import WillyWeatherEntity
from .parsing import (
    condition_for,
    current_entry,
    day_entries,
    day_object,
    first_entry,
    forecast_days,
    get_tz,
    is_daytime,
    next_event,
    parse_local,
    peak_wind,
)

PARALLEL_UPDATES = 0

Getter = Callable[[dict[str, Any], datetime], Any]


@dataclass(frozen=True, kw_only=True)
class WillyWeatherSensorDescription(SensorEntityDescription):
    """Sensor description with a function that reads the value from coordinator data."""

    source: str  # "observations" | "forecast"
    value_fn: Getter
    option: str | None = None  # option that must be on for the sensor to exist


def _obs(*path: str) -> Getter:
    def get(data: dict[str, Any], _now: datetime) -> Any:
        value: Any = data.get("observations")
        for key in path:
            value = value.get(key) if isinstance(value, dict) else None
        return value

    return get


def _tz(data: dict[str, Any]):
    return get_tz(data.get("timezone"))


def _sun_moon(kind: str, key: str) -> Getter:
    def get(data: dict[str, Any], now: datetime) -> datetime | None:
        tz = _tz(data)
        entry = next_event(data, kind, tz, now, key)
        return parse_local(entry.get(key), tz) if entry else None

    return get


def _tide(tide_type: str, field: str) -> Getter:
    def get(data: dict[str, Any], now: datetime) -> Any:
        tz = _tz(data)
        entry = next_event(data, "tides", tz, now, "dateTime", match={"type": tide_type})
        if not entry:
            return None
        return parse_local(entry["dateTime"], tz) if field == "dateTime" else entry.get(field)

    return get


def _current(kind: str, field: str, transform: Callable[[Any], Any] | None = None) -> Getter:
    def get(data: dict[str, Any], now: datetime) -> Any:
        entry = current_entry(data, kind, _tz(data), now)
        value = entry.get(field) if entry else None
        return transform(value) if transform and value is not None else value

    return get


def _uv_now(field: str, night_value: Any, transform: Callable[[Any], Any] | None = None) -> Getter:
    """Current UV reading from the forecast.

    WillyWeather only lists UV for the hours the sun is up. Once the sun has
    set there is nothing close to "now", and UV is then 0 by definition, so say
    that instead of leaving the sensor unknown. This only applies when the key
    does return UV data and the sun really is down.
    """

    def get(data: dict[str, Any], now: datetime) -> Any:
        tz = _tz(data)
        entry = current_entry(data, "uv", tz, now)
        value = entry.get(field) if entry else None
        if value is not None:
            return transform(value) if transform else value
        if forecast_days(data, "uv") and is_daytime(data, now, tz) is False:
            return night_value
        return None

    return get


def _moon_phase(data: dict[str, Any], _now: datetime) -> Any:
    entry = first_entry(data, "moonphases")
    return entry.get("phase") if entry else None


def _precis(data: dict[str, Any], _now: datetime) -> Any:
    entry = first_entry(data, "weather")
    return entry.get("precis") if entry else None


def _region_precis(data: dict[str, Any], _now: datetime) -> Any:
    region = data.get("region_precis") or {}
    days = region.get("days") or []
    entries = days[0].get("entries") if days and isinstance(days[0], dict) else None
    text = entries[0].get("precis") if entries else None
    return text[:255] if isinstance(text, str) else None


def _scale(value: str) -> str:
    return value.replace("-", " ").title()


OBSERVATION_SENSORS: tuple[WillyWeatherSensorDescription, ...] = (
    WillyWeatherSensorDescription(
        key="temperature",
        name="Temperature",
        source="observations",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=_obs("temperature", "temperature"),
    ),
    WillyWeatherSensorDescription(
        key="apparent_temperature",
        name="Apparent temperature",
        source="observations",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=_obs("temperature", "apparentTemperature"),
    ),
    WillyWeatherSensorDescription(
        # A temperature *difference*, so no temperature device class (no °F conversion).
        key="delta_t",
        name="Delta-T",
        source="observations",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="°C",
        icon="mdi:thermometer",
        value_fn=_obs("delta-t", "temperature"),
    ),
    WillyWeatherSensorDescription(
        key="humidity",
        name="Humidity",
        source="observations",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=_obs("humidity", "percentage"),
    ),
    WillyWeatherSensorDescription(
        key="dew_point",
        name="Dew point",
        source="observations",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=_obs("dewPoint", "temperature"),
    ),
    WillyWeatherSensorDescription(
        key="pressure",
        suggested_display_precision=1,
        name="Pressure",
        source="observations",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.HPA,
        value_fn=_obs("pressure", "pressure"),
    ),
    WillyWeatherSensorDescription(
        key="wind_speed",
        suggested_display_precision=0,
        name="Wind speed",
        source="observations",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        value_fn=_obs("wind", "speed"),
    ),
    WillyWeatherSensorDescription(
        key="wind_gust",
        suggested_display_precision=0,
        name="Wind gust",
        source="observations",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        value_fn=_obs("wind", "gustSpeed"),
    ),
    WillyWeatherSensorDescription(
        key="wind_bearing",
        name="Wind bearing",
        source="observations",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=DEGREE,
        icon="mdi:compass",
        value_fn=_obs("wind", "direction"),
    ),
    WillyWeatherSensorDescription(
        key="wind_direction",
        name="Wind direction",
        source="observations",
        icon="mdi:compass",
        value_fn=_obs("wind", "directionText"),
    ),
    WillyWeatherSensorDescription(
        key="cloud_cover",
        name="Cloud cover",
        source="observations",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="oktas",
        icon="mdi:cloud",
        value_fn=_obs("cloud", "oktas"),
    ),
    WillyWeatherSensorDescription(
        key="rain_last_hour",
        name="Rain last hour",
        source="observations",
        device_class=SensorDeviceClass.PRECIPITATION,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        value_fn=_obs("rainfall", "lastHourAmount"),
    ),
    WillyWeatherSensorDescription(
        key="rain_today",
        name="Rain today",
        source="observations",
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        value_fn=_obs("rainfall", "todayAmount"),
    ),
    WillyWeatherSensorDescription(
        key="rain_since_9am",
        name="Rain since 9am",
        source="observations",
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        value_fn=_obs("rainfall", "since9AMAmount"),
    ),
)

FORECAST_SENSORS: tuple[WillyWeatherSensorDescription, ...] = (
    WillyWeatherSensorDescription(
        key="summary",
        name="Forecast summary",
        source="forecast",
        icon="mdi:text-short",
        value_fn=_precis,
    ),
    WillyWeatherSensorDescription(
        key="extended_forecast",
        name="Extended forecast",
        source="forecast",
        icon="mdi:text-long",
        option=CONF_INCLUDE_REGION_PRECIS,
        value_fn=_region_precis,
    ),
    WillyWeatherSensorDescription(
        key="sunrise",
        name="Sunrise",
        source="forecast",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:weather-sunset-up",
        value_fn=_sun_moon("sunrisesunset", "riseDateTime"),
    ),
    WillyWeatherSensorDescription(
        key="sunset",
        name="Sunset",
        source="forecast",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:weather-sunset-down",
        value_fn=_sun_moon("sunrisesunset", "setDateTime"),
    ),
    WillyWeatherSensorDescription(
        key="moonrise",
        name="Moonrise",
        source="forecast",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:moon-waxing-crescent",
        value_fn=_sun_moon("moonphases", "riseDateTime"),
    ),
    WillyWeatherSensorDescription(
        key="moonset",
        name="Moonset",
        source="forecast",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:moon-waning-crescent",
        value_fn=_sun_moon("moonphases", "setDateTime"),
    ),
    WillyWeatherSensorDescription(
        key="moon_phase",
        name="Moon phase",
        source="forecast",
        icon="mdi:moon-full",
        value_fn=_moon_phase,
    ),
    WillyWeatherSensorDescription(
        key="next_high_tide",
        name="Next high tide",
        source="forecast",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:waves-arrow-up",
        option=CONF_INCLUDE_TIDES,
        value_fn=_tide("high", "dateTime"),
    ),
    WillyWeatherSensorDescription(
        key="next_low_tide",
        name="Next low tide",
        source="forecast",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:waves",
        option=CONF_INCLUDE_TIDES,
        value_fn=_tide("low", "dateTime"),
    ),
    WillyWeatherSensorDescription(
        key="next_high_tide_height",
        name="Next high tide height",
        source="forecast",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        option=CONF_INCLUDE_TIDES,
        value_fn=_tide("high", "height"),
    ),
    WillyWeatherSensorDescription(
        key="next_low_tide_height",
        name="Next low tide height",
        source="forecast",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        option=CONF_INCLUDE_TIDES,
        value_fn=_tide("low", "height"),
    ),
    WillyWeatherSensorDescription(
        key="uv_index",
        name="UV index",
        source="forecast",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-sunny-alert",
        option=CONF_INCLUDE_UV,
        value_fn=_uv_now("index", 0),
    ),
    WillyWeatherSensorDescription(
        key="uv_alert",
        name="UV alert",
        source="forecast",
        icon="mdi:weather-sunny-alert",
        option=CONF_INCLUDE_UV,
        value_fn=_uv_now("scale", "Low", _scale),
    ),
    WillyWeatherSensorDescription(
        key="swell_height",
        name="Swell height",
        source="forecast",
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfLength.METERS,
        icon="mdi:waves",
        option=CONF_INCLUDE_SWELL,
        value_fn=_current("swell", "height"),
    ),
    WillyWeatherSensorDescription(
        key="swell_period",
        name="Swell period",
        source="forecast",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        icon="mdi:waves",
        option=CONF_INCLUDE_SWELL,
        value_fn=_current("swell", "period"),
    ),
    WillyWeatherSensorDescription(
        key="swell_direction",
        name="Swell direction",
        source="forecast",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=DEGREE,
        icon="mdi:compass",
        option=CONF_INCLUDE_SWELL,
        value_fn=_current("swell", "direction"),
    ),
    WillyWeatherSensorDescription(
        key="swell_direction_text",
        name="Swell direction text",
        source="forecast",
        icon="mdi:compass",
        option=CONF_INCLUDE_SWELL,
        value_fn=_current("swell", "directionText"),
    ),
)


# --- per-day forecast sensors ------------------------------------------------
def _entry_value(kind: str, field: str) -> Callable[[dict[str, Any], int, datetime], Any]:
    def get(data: dict[str, Any], day: int, _tz) -> Any:
        entry = first_entry(data, kind, day)
        return entry.get(field) if entry else None

    return get


def _day_icon(data: dict[str, Any], day: int, _tz) -> Any:
    return condition_for(first_entry(data, "weather", day))


def _rain_range(data: dict[str, Any], day: int, _tz) -> Any:
    entry = first_entry(data, "rainfall", day)
    if not entry:
        return None
    start, end = entry.get("startRange"), entry.get("endRange")
    if end is None:
        return None
    if start is None:
        return f"<{end} mm"
    return f"{start} mm" if start == end else f"{start}-{end} mm"


def _rain_min(data: dict[str, Any], day: int, _tz) -> Any:
    entry = first_entry(data, "rainfall", day)
    if not entry or entry.get("endRange") is None:
        return None
    return entry.get("startRange") or 0


def _uv_alert_field(field: str) -> Callable[[dict[str, Any], int, Any], Any]:
    def get(data: dict[str, Any], day: int, _tz) -> Any:
        obj = day_object(data, "uv", day)
        alert = obj.get("alert") if obj else None
        return alert.get(field) if isinstance(alert, dict) else None

    return get


def _light(field: str) -> Callable[[dict[str, Any], int, Any], Any]:
    def get(data: dict[str, Any], day: int, tz) -> Any:
        entry = first_entry(data, "sunrisesunset", day)
        return parse_local(entry.get(field), tz) if entry else None

    return get


def _wind_field(field: str) -> Callable[[dict[str, Any], int, Any], Any]:
    def get(data: dict[str, Any], day: int, _tz) -> Any:
        peak = peak_wind(day_entries(data, "wind", day))
        return peak.get(field) if peak else None

    return get


@dataclass(frozen=True, kw_only=True)
class ForecastDaySpec:
    """How to build one per-day forecast sensor."""

    value_fn: Callable[[dict[str, Any], int, Any], Any]
    device_class: SensorDeviceClass | None = None
    state_class: SensorStateClass | None = None
    unit: str | None = None
    icon: str | None = None


_MM = UnitOfPrecipitationDepth.MILLIMETERS
FORECAST_DAY_SENSORS: dict[str, ForecastDaySpec] = {
    "icon": ForecastDaySpec(value_fn=_day_icon, icon="mdi:weather-partly-cloudy"),
    "precis": ForecastDaySpec(value_fn=_entry_value("weather", "precis"), icon="mdi:text"),
    "temp_min": ForecastDaySpec(
        value_fn=_entry_value("weather", "min"),
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        unit=UnitOfTemperature.CELSIUS,
    ),
    "temp_max": ForecastDaySpec(
        value_fn=_entry_value("weather", "max"),
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        unit=UnitOfTemperature.CELSIUS,
    ),
    "rain_probability": ForecastDaySpec(
        value_fn=_entry_value("rainfall", "probability"),
        state_class=SensorStateClass.MEASUREMENT,
        unit=PERCENTAGE,
        icon="mdi:water-percent",
    ),
    "rain_amount_range": ForecastDaySpec(value_fn=_rain_range, icon="mdi:weather-rainy"),
    "rain_amount_min": ForecastDaySpec(
        value_fn=_rain_min, device_class=SensorDeviceClass.PRECIPITATION, unit=_MM
    ),
    "rain_amount_max": ForecastDaySpec(
        value_fn=_entry_value("rainfall", "endRange"),
        device_class=SensorDeviceClass.PRECIPITATION,
        unit=_MM,
    ),
    "uv_index": ForecastDaySpec(
        value_fn=_uv_alert_field("maxIndex"),
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-sunny",
    ),
    "uv_alert": ForecastDaySpec(value_fn=_uv_alert_field("scale"), icon="mdi:weather-sunny-alert"),
    "sunrise": ForecastDaySpec(
        value_fn=_light("firstLightDateTime"),
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:weather-sunset-up",
    ),
    "sunset": ForecastDaySpec(
        value_fn=_light("lastLightDateTime"),
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:weather-sunset-down",
    ),
    "wind_speed": ForecastDaySpec(
        value_fn=_wind_field("speed"),
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        unit=UnitOfSpeed.KILOMETERS_PER_HOUR,
    ),
    "wind_direction": ForecastDaySpec(
        value_fn=_wind_field("direction"), unit=DEGREE, icon="mdi:compass"
    ),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WillyWeatherConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors for the options the user selected."""
    runtime = entry.runtime_data
    options = entry.options
    entities: list[SensorEntity] = [
        WillyWeatherSensor(runtime.observations, entry, d) for d in OBSERVATION_SENSORS
    ]
    for desc in FORECAST_SENSORS:
        if desc.option is None or options.get(
            desc.option, DEFAULT_OPTIONAL.get(desc.option, False)
        ):
            entities.append(WillyWeatherSensor(runtime.forecast, entry, desc))

    days = int(options.get(CONF_FORECAST_SENSOR_DAYS, DEFAULT_FORECAST_SENSOR_DAYS))
    for key in options.get(CONF_FORECAST_SENSORS, DEFAULT_FORECAST_SENSORS):
        spec = FORECAST_DAY_SENSORS.get(key)
        required = FORECAST_SENSOR_REQUIRES.get(key)
        if spec is None or (
            required and not options.get(required, DEFAULT_OPTIONAL.get(required, False))
        ):
            continue
        for day in range(days):
            entities.append(WillyWeatherForecastDaySensor(runtime.forecast, entry, key, spec, day))
    async_add_entities(entities)


class WillyWeatherSensor(WillyWeatherEntity, SensorEntity):
    """A sensor backed by a description."""

    entity_description: WillyWeatherSensorDescription

    def __init__(
        self,
        coordinator: WillyWeatherCoordinator,
        entry: WillyWeatherConfigEntry,
        description: WillyWeatherSensorDescription,
    ) -> None:
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        """Unavailable (not unknown) when the key may not request this data."""
        option = self.entity_description.option
        denied: set[str] = getattr(self.coordinator, "denied_types", set())
        if option and OPTIONAL_FORECAST_TYPES.get(option) in denied:
            return False
        return super().available

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data, dt_util.now())


class WillyWeatherForecastDaySensor(WillyWeatherEntity, SensorEntity):
    """One value for one forecast day (day 0 is today)."""

    def __init__(
        self,
        coordinator: WillyWeatherCoordinator,
        entry: WillyWeatherConfigEntry,
        key: str,
        spec: ForecastDaySpec,
        day: int,
    ) -> None:
        super().__init__(coordinator, entry, f"forecast_{key}_day_{day}")
        self._spec = spec
        self._day = day
        self._requires = FORECAST_SENSOR_REQUIRES.get(key)
        self._attr_name = f"{FORECAST_SENSOR_LABELS[key]} day {day}"
        self._attr_device_class = spec.device_class
        self._attr_state_class = spec.state_class
        self._attr_native_unit_of_measurement = spec.unit
        self._attr_icon = spec.icon

    @property
    def available(self) -> bool:
        """Unavailable (not unknown) when the key may not request this data."""
        denied: set[str] = getattr(self.coordinator, "denied_types", set())
        if self._requires and OPTIONAL_FORECAST_TYPES.get(self._requires) in denied:
            return False
        return super().available

    @property
    def native_value(self) -> Any:
        data = self.coordinator.data
        return self._spec.value_fn(data, self._day, _tz(data))
