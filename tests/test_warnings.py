"""Warning sensors: failure must never read as all-clear."""

from __future__ import annotations

from datetime import timedelta

import aiohttp
import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .conftest import BASE, LOCATION_ID, warning

WARNINGS = f"{BASE}/locations/{LOCATION_ID}/warnings.json"
STORM = "binary_sensor.example_town_storm_warning"
ANY = "binary_sensor.example_town_any_warning"
FLOOD = "binary_sensor.example_town_flood_warning"


async def _setup(hass, entry):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _poll(hass, freezer: FrozenDateTimeFactory, minutes: float):
    freezer.tick(timedelta(minutes=minutes))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_no_warnings_is_off(hass: HomeAssistant, api, mock_entry):
    await _setup(hass, mock_entry)
    assert hass.states.get(STORM).state == STATE_OFF
    assert hass.states.get(ANY).state == STATE_OFF


async def test_matching_warning_is_on(hass, api, mock_entry):
    api.clear_requests()
    _register_weather(api)
    api.get(WARNINGS, json=[warning("storm")])
    await _setup(hass, mock_entry)
    assert hass.states.get(STORM).state == STATE_ON
    assert hass.states.get(FLOOD).state == STATE_OFF
    assert hass.states.get(ANY).state == STATE_ON
    attrs = hass.states.get(STORM).attributes
    assert attrs["warning_count"] == 1
    assert attrs["warnings"][0]["name"] == "Severe Thunderstorm Warning"


def _register_weather(api):
    from .conftest import _weather_response

    api.get(f"{BASE}/locations/{LOCATION_ID}/weather.json", side_effect=_weather_response)


async def test_expired_warning_is_off_but_missing_expiry_is_on(hass, api, mock_entry):
    api.clear_requests()
    _register_weather(api)
    api.get(WARNINGS, json=[warning("storm", timedelta(hours=-1)), warning("flood", None)])
    await _setup(hass, mock_entry)
    assert hass.states.get(STORM).state == STATE_OFF
    assert hass.states.get(FLOOD).state == STATE_ON  # no expiry: treat as active


async def test_unknown_classification_still_trips_any(hass, api, mock_entry):
    api.clear_requests()
    _register_weather(api)
    api.get(WARNINGS, json=[warning("something-new")])
    await _setup(hass, mock_entry)
    assert hass.states.get(ANY).state == STATE_ON


async def test_failure_at_startup_is_unavailable_not_off(hass, api, mock_entry):
    api.clear_requests()
    _register_weather(api)
    api.get(WARNINGS, exc=aiohttp.ClientError())
    await _setup(hass, mock_entry)
    assert hass.states.get(STORM).state == STATE_UNAVAILABLE
    # weather still works despite the warnings outage
    assert hass.states.get("weather.example_town").state != STATE_UNAVAILABLE


@pytest.mark.parametrize("status", [401, 403, 404, 429, 500])
async def test_http_error_never_reads_as_no_warnings(hass, api, mock_entry, status):
    api.clear_requests()
    _register_weather(api)
    api.get(WARNINGS, status=status)
    await _setup(hass, mock_entry)
    state = hass.states.get(STORM)
    assert state is None or state.state == STATE_UNAVAILABLE


async def test_stale_data_kept_then_unavailable(hass, api, mock_entry, freezer):
    api.clear_requests()
    _register_weather(api)
    api.get(WARNINGS, json=[warning("storm", timedelta(hours=12))])
    await _setup(hass, mock_entry)
    assert hass.states.get(STORM).state == STATE_ON

    # warnings API goes down
    api.clear_requests()
    _register_weather(api)
    api.get(WARNINGS, status=500)
    # within 3 intervals (45 min): keep showing the last known warning
    await _poll(hass, freezer, 16)
    assert hass.states.get(STORM).state == STATE_ON
    # well past the staleness limit: unavailable, never off
    await _poll(hass, freezer, 60)
    await _poll(hass, freezer, 60)
    assert hass.states.get(STORM).state == STATE_UNAVAILABLE


async def test_recovers_after_outage(hass, api, mock_entry, freezer):
    api.clear_requests()
    _register_weather(api)
    api.get(WARNINGS, status=500)
    await _setup(hass, mock_entry)
    assert hass.states.get(STORM).state == STATE_UNAVAILABLE
    api.clear_requests()
    _register_weather(api)
    api.get(WARNINGS, json=[])
    await _poll(hass, freezer, 40)  # past backoff
    assert hass.states.get(STORM).state == STATE_OFF
    assert dt_util.utcnow()
