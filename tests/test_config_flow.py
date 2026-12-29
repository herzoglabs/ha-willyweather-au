"""Config flow: suburb search, location choice, reauth, options."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY
from homeassistant.data_entry_flow import FlowResultType

from custom_components.willyweather_au.const import (
    CONF_LOCATION_ID,
    CONF_LOCATION_NAME,
    CONF_QUERY,
    DOMAIN,
)

from .conftest import API_KEY, BASE, LOCATION_ID

USER = {CONF_API_KEY: API_KEY, CONF_QUERY: "Example Town"}


async def _start(hass):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def test_single_result_creates_entry(hass, api):
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Example Town, VIC 3000"
    assert result["data"] == {
        CONF_API_KEY: API_KEY,
        CONF_LOCATION_ID: LOCATION_ID,
        CONF_LOCATION_NAME: "Example Town",
    }
    assert "latitude" not in str(result["data"]).lower()


async def test_multiple_results_lets_user_choose(hass, aioclient_mock):
    aioclient_mock.get(
        f"{BASE}/search.json",
        json=[
            {"id": 1, "name": "Example", "state": "VIC", "postcode": "3001"},
            {"id": LOCATION_ID, "name": "Example Town", "state": "VIC", "postcode": "3000"},
        ],
    )
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["step_id"] == "location"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_LOCATION_ID: str(LOCATION_ID)}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_LOCATION_ID] == LOCATION_ID


async def test_never_uses_home_coordinates(hass, api):
    hass.config.latitude, hass.config.longitude = -37.123456, 144.654321
    result = await _start(hass)
    await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    for call in api.mock_calls:
        assert "37.12" not in str(call) and "144.65" not in str(call)
        assert "lat" not in str(call[1]).lower().split("?")[-1]


async def test_errors(hass, aioclient_mock):
    for status, error in (
        (401, "invalid_auth"),
        (403, "access_denied"),
        (429, "rate_limited"),
        (500, "unknown"),
    ):
        aioclient_mock.clear_requests()
        aioclient_mock.get(f"{BASE}/search.json", status=status)
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
        assert result["errors"] == {"base": error}, status

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE}/search.json", json=[])
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["errors"] == {"base": "no_results"}


async def test_duplicate_location_aborts(hass, api, mock_entry):
    mock_entry.add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth(hass, api, mock_entry):
    mock_entry.add_to_hass(hass)
    result = await mock_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    api.clear_requests()
    api.get("https://api.willyweather.com.au/v2/NEWKEY123456/search.json", status=401)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "NEWKEY123456"}
    )
    assert result["errors"] == {"base": "invalid_auth"}
    api.clear_requests()
    api.get(
        "https://api.willyweather.com.au/v2/NEWKEY123456/search.json",
        json=[{"id": LOCATION_ID, "name": "x"}],
    )
    api.get(
        f"https://api.willyweather.com.au/v2/NEWKEY123456/locations/{LOCATION_ID}/warnings.json",
        json=[],
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "NEWKEY123456"}
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_successful"
    assert mock_entry.data[CONF_API_KEY] == "NEWKEY123456"


async def test_options_flow(hass, api, mock_entry):
    mock_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(mock_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    defaults = {
        k.schema: k.default()
        for k in result["data_schema"].schema
        if hasattr(k, "default") and callable(k.default)
    }
    defaults["forecast_interval"] = 120
    result = await hass.config_entries.options.async_configure(result["flow_id"], defaults)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_entry.options["forecast_interval"] == 120
