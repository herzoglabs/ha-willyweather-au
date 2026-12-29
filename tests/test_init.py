"""Setup, migration, entity pruning, diagnostics, polling behaviour."""

from __future__ import annotations

from datetime import timedelta

import aiohttp
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.willyweather_au.const import DOMAIN
from custom_components.willyweather_au.coordinator import in_quiet_hours

from .conftest import API_KEY, BASE, LOCATION_ID, _weather_response


async def test_setup_and_unload(hass, api, mock_entry):
    mock_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_entry.state is ConfigEntryState.LOADED
    assert await hass.config_entries.async_unload(mock_entry.entry_id)
    assert mock_entry.state is ConfigEntryState.NOT_LOADED


async def test_weather_data_failure_retries_setup(hass, aioclient_mock, mock_entry):
    aioclient_mock.get(f"{BASE}/locations/{LOCATION_ID}/weather.json", exc=aiohttp.ClientError())
    aioclient_mock.get(f"{BASE}/locations/{LOCATION_ID}/warnings.json", json=[])
    mock_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_entry.entry_id)
    assert mock_entry.state is ConfigEntryState.SETUP_RETRY


async def test_bad_key_starts_reauth(hass, aioclient_mock, mock_entry):
    aioclient_mock.get(f"{BASE}/locations/{LOCATION_ID}/weather.json", status=401)
    mock_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_entry.entry_id)
    assert mock_entry.state is ConfigEntryState.SETUP_ERROR
    assert any(
        f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress()
    )


async def test_migrates_version_1_entries(hass, api):
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        unique_id="willyweather_au_4950",
        data={"api_key": API_KEY, "station_id": "4950", "station_name": "Example Town"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.version == 2
    assert entry.data["location_id"] == 4950 and "station_id" not in entry.data
    assert entry.unique_id == "4950"


async def _submit_options(hass, entry, **changes):
    """Submit the options form the way the UI does, on an entry that is set up."""
    result = await hass.config_entries.options.async_init(entry.entry_id)
    values = {
        k.schema: k.default()
        for k in result["data_schema"].schema
        if hasattr(k, "default") and callable(k.default)
    }
    values.update(changes)
    result = await hass.config_entries.options.async_configure(result["flow_id"], values)
    await hass.async_block_till_done()
    return result


async def test_saving_options_on_a_running_entry_works(hass, api, mock_entry):
    """Regression: an extra update listener made OptionsFlowWithReload raise on submit."""
    from homeassistant.data_entry_flow import FlowResultType

    mock_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    result = await _submit_options(hass, mock_entry, forecast_interval=120, include_uv=True)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_entry.options["forecast_interval"] == 120


async def test_disabling_options_removes_entities(hass, api, mock_entry):
    mock_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_entry, options={"include_warnings": True, "include_tides": True}
    )
    await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    reg = er.async_get(hass)
    assert reg.async_get_entity_id("sensor", DOMAIN, f"{LOCATION_ID}_next_high_tide")
    await _submit_options(hass, mock_entry, include_warnings=False, include_tides=False)
    assert not reg.async_get_entity_id("sensor", DOMAIN, f"{LOCATION_ID}_next_high_tide")
    assert not reg.async_get_entity_id("binary_sensor", DOMAIN, f"{LOCATION_ID}_storm_warning")


async def test_denied_optional_forecast_types_fall_back_once(hass, aioclient_mock, mock_entry):
    calls = []

    async def weather(method, url, data):
        from .helpers import json_response

        query = dict(url.query)
        calls.append(query.get("forecasts"))
        if query.get("observational") == "true":
            return await _weather_response(method, url, data)
        if "uv" in (query.get("forecasts") or ""):
            return json_response({"error": {"code": "invalid-request-parameters"}}, 400)
        return await _weather_response(method, url, data)

    aioclient_mock.get(f"{BASE}/locations/{LOCATION_ID}/weather.json", side_effect=weather)
    aioclient_mock.get(f"{BASE}/locations/{LOCATION_ID}/warnings.json", json=[])
    mock_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_entry, options={"include_uv": True})
    await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_entry.state is ConfigEntryState.LOADED
    assert mock_entry.runtime_data.forecast.denied_types == {"uv"}
    seen = sum("uv" in (c or "") for c in calls)
    await mock_entry.runtime_data.forecast.async_refresh()
    assert sum("uv" in (c or "") for c in calls) == seen  # never requested again
    assert mock_entry.runtime_data.forecast._requested_types().count("wind") == 1


async def test_diagnostics_have_no_secrets(hass, api, mock_entry, hass_client):
    from homeassistant.components.diagnostics import REDACTED  # noqa: F401

    from custom_components.willyweather_au.diagnostics import async_get_config_entry_diagnostics

    mock_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    diag = await async_get_config_entry_diagnostics(hass, mock_entry)
    text = str(diag)
    assert API_KEY not in text
    assert diag["entry"]["api_key"] == "**REDACTED**"


def test_quiet_hours_window():
    from datetime import datetime

    assert in_quiet_hours(datetime(2026, 1, 1, 23), 21, 7)
    assert in_quiet_hours(datetime(2026, 1, 1, 3), 21, 7)
    assert not in_quiet_hours(datetime(2026, 1, 1, 12), 21, 7)
    assert in_quiet_hours(datetime(2026, 1, 1, 2), 1, 6)
    assert not in_quiet_hours(datetime(2026, 1, 1, 8), 1, 6)
    assert not in_quiet_hours(datetime(2026, 1, 1, 8), 5, 5)


async def test_each_coordinator_polls_on_its_own_schedule(hass, api, mock_entry, freezer):
    mock_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    rt = mock_entry.runtime_data
    assert rt.warnings.update_interval == timedelta(minutes=15)
    assert rt.forecast.base_minutes == 60
    assert rt.observations.base_minutes == 10


async def test_failures_back_off(hass, api, mock_entry, freezer):
    mock_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    rt = mock_entry.runtime_data
    base = rt.warnings.update_interval
    api.clear_requests()
    api.get(f"{BASE}/locations/{LOCATION_ID}/warnings.json", status=500)
    await rt.warnings.async_refresh()
    assert rt.warnings.update_interval == base * 2
    await rt.warnings.async_refresh()
    assert rt.warnings.update_interval == base * 4
    api.clear_requests()
    api.get(f"{BASE}/locations/{LOCATION_ID}/warnings.json", json=[])
    await rt.warnings.async_refresh()
    assert rt.warnings.update_interval == base


async def test_403_on_optional_forecast_types_is_treated_as_not_enabled(
    hass, aioclient_mock, mock_entry
):
    """WillyWeather documents 403 as 'unauthorised request parameters'."""
    from .helpers import json_response

    async def weather(method, url, data):
        query = dict(url.query)
        if query.get("observational") == "true":
            return await _weather_response(method, url, data)
        if "tides" in (query.get("forecasts") or ""):
            return json_response({}, 403)
        return await _weather_response(method, url, data)

    aioclient_mock.get(f"{BASE}/locations/{LOCATION_ID}/weather.json", side_effect=weather)
    aioclient_mock.get(f"{BASE}/locations/{LOCATION_ID}/warnings.json", json=[])
    mock_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_entry, options={"include_tides": True})
    await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_entry.state is ConfigEntryState.LOADED
    assert mock_entry.runtime_data.forecast.denied_types == {"tides"}


def test_defaults_uv_on_and_rare_warnings_off():
    from custom_components.willyweather_au.const import DEFAULT_OPTIONAL, DEFAULT_WARNING_TYPES

    assert DEFAULT_OPTIONAL["include_uv"] is True
    assert not {"tornado", "tsunami", "hurricane"} & set(DEFAULT_WARNING_TYPES)
