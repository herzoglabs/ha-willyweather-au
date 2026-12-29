"""Constants for the WillyWeather integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "willyweather_au"
ATTRIBUTION: Final = "Weather data from WillyWeather (willyweather.com.au)"
MANUFACTURER: Final = "WillyWeather"

# --- API ---------------------------------------------------------------------
API_BASE_URL: Final = "https://api.willyweather.com.au/v2"
API_TIMEOUT: Final = 15  # seconds
API_MAX_RESPONSE_BYTES: Final = 5 * 1024 * 1024
API_UNITS: Final = (
    "distance:km,temperature:c,amount:mm,speed:km/h,pressure:hpa,tideHeight:m,swellHeight:m"
)
FORECAST_DAYS: Final = 7

# --- Config entry data -------------------------------------------------------
CONF_LOCATION_ID: Final = "location_id"
CONF_LOCATION_NAME: Final = "location_name"
CONF_QUERY: Final = "query"

# --- Options -----------------------------------------------------------------
CONF_OBSERVATION_INTERVAL: Final = "observation_interval"
CONF_FORECAST_INTERVAL: Final = "forecast_interval"
CONF_WARNINGS_INTERVAL: Final = "warnings_interval"
CONF_QUIET_HOURS: Final = "quiet_hours"
CONF_QUIET_START: Final = "quiet_start"
CONF_QUIET_END: Final = "quiet_end"
CONF_INCLUDE_WIND: Final = "include_wind"
CONF_INCLUDE_UV: Final = "include_uv"
CONF_INCLUDE_TIDES: Final = "include_tides"
CONF_INCLUDE_SWELL: Final = "include_swell"
CONF_INCLUDE_REGION_PRECIS: Final = "include_region_precis"
CONF_INCLUDE_WARNINGS: Final = "include_warnings"
CONF_WARNING_TYPES: Final = "warning_types"
CONF_FORECAST_SENSORS: Final = "forecast_sensors"
CONF_FORECAST_SENSOR_DAYS: Final = "forecast_sensor_days"

DEFAULT_OBSERVATION_INTERVAL: Final = 10  # minutes
DEFAULT_FORECAST_INTERVAL: Final = 60
DEFAULT_WARNINGS_INTERVAL: Final = 15
DEFAULT_QUIET_HOURS: Final = True
DEFAULT_QUIET_START: Final = 21
DEFAULT_QUIET_END: Final = 7
QUIET_HOURS_MULTIPLIER: Final = 3  # observations/forecast poll 3x slower
MIN_OBSERVATION_INTERVAL: Final = 1
MIN_FORECAST_INTERVAL: Final = 1
MIN_WARNINGS_INTERVAL: Final = 1
MAX_INTERVAL: Final = 1440  # once a day
# Data is shown as unavailable once it is older than this many poll intervals.
STALE_AFTER_INTERVALS: Final = 3
# Failed refreshes back off by 2**failures, up to this multiple of the interval.
MAX_BACKOFF_MULTIPLIER: Final = 8

# Forecast types every API key can request, and the ones that need extra
# permissions on the key (WillyWeather returns "invalid-request-parameters").
CORE_FORECAST_TYPES: Final = (
    "weather",
    "precis",
    "sunrisesunset",
    "moonphases",
    "rainfall",
    "rainfallprobability",
    "temperature",
)
OPTIONAL_FORECAST_TYPES: Final = {
    CONF_INCLUDE_WIND: "wind",
    CONF_INCLUDE_UV: "uv",
    CONF_INCLUDE_TIDES: "tides",
    CONF_INCLUDE_SWELL: "swell",
}
DEFAULT_OPTIONAL: Final = {
    CONF_INCLUDE_WIND: True,
    CONF_INCLUDE_UV: False,
    CONF_INCLUDE_TIDES: False,
    CONF_INCLUDE_SWELL: False,
}

# Every warning classification WillyWeather documents (a fixed list), with a label
# and icon. The key is the classification with "-" replaced by "_".
WARNING_TYPES: Final = {
    "avalanche": ("Avalanche", "mdi:snowflake-alert"),
    "blizzard": ("Blizzard", "mdi:weather-snowy-heavy"),
    "closed_water": ("Closed water", "mdi:water-off"),
    "cold": ("Cold", "mdi:snowflake-thermometer"),
    "cold_rain": ("Cold rain", "mdi:weather-snowy-rainy"),
    "dust_smoke_pollution": ("Dust, smoke or pollution", "mdi:weather-hazy"),
    "earthquake": ("Earthquake", "mdi:home-alert"),
    "farming": ("Farming", "mdi:barley"),
    "fire": ("Fire", "mdi:fire-alert"),
    "flood": ("Flood", "mdi:water-alert"),
    "fog": ("Fog", "mdi:weather-fog"),
    "frost": ("Frost", "mdi:snowflake-alert"),
    "fruit_disease": ("Fruit disease", "mdi:fruit-cherries"),
    "general": ("General", "mdi:alert-circle"),
    "hazmat": ("Hazardous materials", "mdi:biohazard"),
    "heat": ("Heat", "mdi:thermometer-alert"),
    "hiking": ("Hiking", "mdi:hiking"),
    "hurricane": ("Cyclone / hurricane", "mdi:weather-hurricane"),
    "leaf_disease": ("Leaf disease", "mdi:leaf-circle"),
    "marine": ("Marine", "mdi:sail-boat"),
    "road": ("Road", "mdi:road-variant"),
    "sheep": ("Sheep", "mdi:sheep"),
    "snow": ("Snow", "mdi:snowflake-alert"),
    "storm": ("Storm", "mdi:weather-lightning-rainy"),
    "strong_wind": ("Strong wind", "mdi:wind-power"),
    "surf": ("Surf", "mdi:surfing"),
    "tornado": ("Tornado", "mdi:weather-tornado"),
    "tsunami": ("Tsunami", "mdi:waves-arrow-up"),
    "typhoon": ("Typhoon", "mdi:weather-hurricane"),
    "volcano": ("Volcano", "mdi:volcano"),
    "wind_chill": ("Wind chill", "mdi:snowflake-thermometer"),
}
DEFAULT_WARNING_TYPES: Final = [
    "storm",
    "flood",
    "fire",
    "heat",
    "strong_wind",
    "frost",
    "cold_rain",
    "snow",
    "hurricane",
    "tsunami",
    "fog",
    "dust_smoke_pollution",
    "tornado",
    "cold",
]


def classification_of(key: str) -> str:
    """The API classification for a warning sensor key (``strong_wind`` -> ``strong-wind``)."""
    return key.replace("_", "-")


# Per-day forecast sensors (option labels). Extra data needed is in FORECAST_SENSOR_REQUIRES.
FORECAST_SENSOR_LABELS: Final = {
    "icon": "Condition",
    "precis": "Summary",
    "temp_min": "Min temperature",
    "temp_max": "Max temperature",
    "rain_probability": "Rain probability",
    "rain_amount_range": "Rain amount range",
    "rain_amount_min": "Rain amount min",
    "rain_amount_max": "Rain amount max",
    "uv_index": "UV max index",
    "uv_alert": "UV alert",
    "sunrise": "First light",
    "sunset": "Last light",
    "wind_speed": "Wind speed",
    "wind_direction": "Wind direction",
}
FORECAST_SENSOR_REQUIRES: Final = {
    "uv_index": CONF_INCLUDE_UV,
    "uv_alert": CONF_INCLUDE_UV,
    "wind_speed": CONF_INCLUDE_WIND,
    "wind_direction": CONF_INCLUDE_WIND,
}
DEFAULT_FORECAST_SENSORS: Final = [
    "icon",
    "precis",
    "temp_min",
    "temp_max",
    "rain_probability",
    "rain_amount_range",
]
DEFAULT_FORECAST_SENSOR_DAYS: Final = 0  # off unless the user asks for them
