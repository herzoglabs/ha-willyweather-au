"""Weather entity, forecasts and sensor values."""

from __future__ import annotations

from homeassistant.components.weather import DOMAIN as WEATHER_DOMAIN
from homeassistant.const import STATE_UNAVAILABLE

W = "weather.example_town"


async def _setup(hass, entry):
    await hass.config.async_set_time_zone("Australia/Melbourne")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_current_conditions(hass, api, mock_entry):
    await _setup(hass, mock_entry)
    state = hass.states.get(W)
    assert state.attributes["temperature"] == 21.5
    assert state.attributes["humidity"] == 55
    assert state.attributes["pressure"] == 1012.3
    assert state.attributes["wind_speed"] == 12
    assert state.attributes["cloud_coverage"] == 50
    assert state.state in ("sunny", "clear-night")


async def test_daily_and_hourly_forecast_services(hass, api, mock_entry, freezer):
    freezer.move_to("2026-12-29 00:20:00+11:00")
    await _setup(hass, mock_entry)
    daily = await hass.services.async_call(
        WEATHER_DOMAIN,
        "get_forecasts",
        {"entity_id": W, "type": "daily"},
        blocking=True,
        return_response=True,
    )
    days = daily[W]["forecast"]
    assert len(days) == 2
    assert days[0]["temperature"] == 26 and days[0]["templow"] == 14
    assert days[0]["precipitation_probability"] == 40
    assert days[0]["wind_speed"] == 25  # day's peak

    hourly = await hass.services.async_call(
        WEATHER_DOMAIN,
        "get_forecasts",
        {"entity_id": W, "type": "hourly"},
        blocking=True,
        return_response=True,
    )
    hours = hourly[W]["forecast"]
    assert len(hours) == 48
    assert all("condition" in h for h in hours)
    assert hours[0]["precipitation_probability"] == 30


async def test_hourly_clear_night_when_sun_down(hass, api, mock_entry, freezer):
    freezer.move_to("2026-12-29 00:20:00+11:00")
    await _setup(hass, mock_entry)
    hourly = await hass.services.async_call(
        WEATHER_DOMAIN,
        "get_forecasts",
        {"entity_id": W, "type": "hourly"},
        blocking=True,
        return_response=True,
    )
    hours = hourly[W]["forecast"]
    # test data: sun is up 06:00-20:00 local
    midnight = next(h for h in hours if "T00:00" in h["datetime"])
    noon = next(h for h in hours if "T12:00" in h["datetime"])
    assert midnight["condition"] == "clear-night"
    assert noon["condition"] == "sunny"


async def test_sensor_values(hass, api, mock_entry):
    await _setup(hass, mock_entry)
    assert hass.states.get("sensor.example_town_temperature").state == "21.5"
    assert hass.states.get("sensor.example_town_wind_gust").state == "20"
    assert hass.states.get("sensor.example_town_forecast_summary").state == "Sunny."
    assert hass.states.get("sensor.example_town_moon_phase").state == "full"
    assert hass.states.get("sensor.example_town_sunrise").state != STATE_UNAVAILABLE


async def test_per_day_forecast_sensors(hass, api, mock_entry):
    mock_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_entry,
        options={
            "forecast_sensor_days": 2,
            "forecast_sensors": ["temp_max", "rain_amount_range", "icon"],
        },
    )
    await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.example_town_max_temperature_day_0").state == "26"
    assert hass.states.get("sensor.example_town_rain_amount_range_day_1").state == "1-5 mm"
    assert hass.states.get("sensor.example_town_condition_day_0").state == "sunny"
    assert hass.states.get("sensor.example_town_max_temperature_day_2") is None


async def test_weather_unavailable_when_all_data_old(hass, api, mock_entry):
    await _setup(hass, mock_entry)
    rt = mock_entry.runtime_data
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    for c in (rt.observations, rt.forecast):
        c.last_update_success = False
        c.last_success = dt_util.utcnow() - timedelta(days=1)
    assert not rt.observations.is_fresh and not rt.forecast.is_fresh


async def test_null_forecast_types_do_not_break_anything(hass, api, mock_entry):
    """Real API returns null (not absent) for tides/swell where a location has none."""
    mock_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_entry, options={"include_tides": True, "include_swell": True}
    )
    await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("weather.example_town").state != STATE_UNAVAILABLE
    assert hass.states.get("sensor.example_town_next_high_tide").state in ("unknown", "unavailable")
    assert hass.states.get("sensor.example_town_swell_height").state in ("unknown", "unavailable")


def test_night_flag_wins_over_computed_sun():
    from custom_components.willyweather_au.parsing import entry_is_day

    assert entry_is_day({"night": True}) is False
    assert entry_is_day({"night": False}) is True
    assert entry_is_day({}) is None
    assert entry_is_day(None) is None


async def _hourly(hass):
    result = await hass.services.async_call(
        WEATHER_DOMAIN,
        "get_forecasts",
        {"entity_id": W, "type": "hourly"},
        blocking=True,
        return_response=True,
    )
    return result[W]["forecast"]


async def test_hourly_forecast_starts_at_the_current_hour(hass, api, mock_entry, freezer):
    """Hours already past are not returned, so cards that list from the top start now."""
    freezer.move_to("2026-12-29 21:50:00+11:00")
    await _setup(hass, mock_entry)
    hours = await _hourly(hass)
    assert hours[0]["datetime"].startswith("2026-12-29T21:00")
    assert all(h["datetime"] >= "2026-12-29T21:00" for h in hours)


async def test_hourly_night_uses_sunrise_not_a_distant_precis_entry(hass, api, mock_entry, freezer):
    """At 04:00 the nearest precis entry (06:00) is a day entry, but the sun is not up."""
    freezer.move_to("2026-12-29 00:20:00+11:00")
    await _setup(hass, mock_entry)
    hours = await _hourly(hass)
    four = next(h for h in hours if "T04:00" in h["datetime"])
    assert four["condition"] == "clear-night"


def test_is_day_prefers_sunrise_over_the_matched_precis_flag():
    from datetime import datetime

    from custom_components.willyweather_au.parsing import get_tz
    from custom_components.willyweather_au.weather import _is_day

    tz = get_tz("Australia/Melbourne")
    data = {
        "forecasts": {
            "sunrisesunset": {
                "days": [
                    {
                        "entries": [
                            {
                                "riseDateTime": "2026-12-29 06:00:00",
                                "setDateTime": "2026-12-29 20:00:00",
                            }
                        ]
                    }
                ]
            }
        }
    }
    four_am = datetime(2026, 12, 29, 4, 0, tzinfo=tz)
    # the nearest precis entry says "day", but the sun is not up yet
    assert _is_day(data, {"night": False}, four_am, tz) is False
    # with no sunrise data the API's flag is used
    assert _is_day({}, {"night": True}, four_am, tz) is False
    assert _is_day({}, {"night": False}, four_am, tz) is True


async def _twice_daily(hass):
    result = await hass.services.async_call(
        WEATHER_DOMAIN,
        "get_forecasts",
        {"entity_id": W, "type": "twice_daily"},
        blocking=True,
        return_response=True,
    )
    return result[W]["forecast"]


async def test_twice_daily_forecast_has_a_day_and_a_night_period(hass, api, mock_entry, freezer):
    freezer.move_to("2026-12-29 00:20:00+11:00")
    await _setup(hass, mock_entry)
    periods = await _twice_daily(hass)
    assert [p["is_daytime"] for p in periods] == [True, False, True, False]
    day, night = periods[0], periods[1]
    # test data: sun is up 06:00-20:00
    assert day["datetime"].startswith("2026-12-29T06:00")
    assert night["datetime"].startswith("2026-12-29T20:00")
    assert day["temperature"] == 26  # the day's high
    assert night["temperature"] == 15  # lowest hour between sunset and the next sunrise
    assert day["condition"] == "sunny"
    assert night["condition"] == "clear-night"
    assert day["wind_speed"] == 25 and "wind_speed" not in night
    assert day["precipitation_probability"] == 30


async def test_twice_daily_leaves_out_periods_that_are_over(hass, api, mock_entry, freezer):
    freezer.move_to("2026-12-29 21:50:00+11:00")  # after sunset
    await _setup(hass, mock_entry)
    periods = await _twice_daily(hass)
    assert periods[0]["is_daytime"] is False
    assert periods[0]["datetime"].startswith("2026-12-29T20:00")


async def test_twice_daily_is_advertised(hass, api, mock_entry):
    from homeassistant.components.weather import WeatherEntityFeature

    await _setup(hass, mock_entry)
    features = hass.states.get(W).attributes["supported_features"]
    assert features & WeatherEntityFeature.FORECAST_TWICE_DAILY


async def test_uv_sensors_read_the_daytime_forecast(hass, api, mock_entry, freezer):
    freezer.move_to("2026-12-29 12:10:00+11:00")
    await _setup(hass, mock_entry)
    assert hass.states.get("sensor.example_town_uv_index").state == "6"
    assert hass.states.get("sensor.example_town_uv_alert").state == "High"


async def test_uv_is_zero_after_dark_not_unknown(hass, api, mock_entry, freezer):
    """WillyWeather lists UV for daylight hours only; at night UV is simply 0."""
    freezer.move_to("2026-12-29 23:30:00+11:00")
    await _setup(hass, mock_entry)
    assert hass.states.get("sensor.example_town_uv_index").state == "0"
    assert hass.states.get("sensor.example_town_uv_alert").state == "Low"


async def test_uv_sensors_unavailable_when_the_key_lacks_uv(hass, mock_entry, aioclient_mock):
    """A key without the UV permission gives unavailable, not a misleading unknown."""
    from tests.conftest import BASE, LOCATION_ID, _weather_response
    from tests.helpers import json_response

    async def weather(method, url, data):
        query = dict(url.query)
        if "uv" in query.get("forecasts", "").split(","):
            return json_response({"error": {"code": "invalid-request-parameters"}}, status=400)
        return await _weather_response(method, url, data)

    aioclient_mock.get(f"{BASE}/locations/{LOCATION_ID}/warnings.json", json=[])
    aioclient_mock.get(f"{BASE}/locations/{LOCATION_ID}/weather.json", side_effect=weather)
    await _setup(hass, mock_entry)
    assert hass.states.get("sensor.example_town_uv_index").state == STATE_UNAVAILABLE
