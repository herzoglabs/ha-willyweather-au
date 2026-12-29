"""API client: error mapping and secret hygiene."""

from __future__ import annotations

import aiohttp
import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.willyweather_au.api import (
    WillyWeatherAccessError,
    WillyWeatherAuthError,
    WillyWeatherClient,
    WillyWeatherConnectionError,
    WillyWeatherInvalidParametersError,
    WillyWeatherNotFoundError,
    WillyWeatherRateLimitError,
    WillyWeatherResponseError,
    WillyWeatherServerError,
)

from .conftest import API_KEY, BASE, LOCATION_ID

WARNINGS = f"{BASE}/locations/{LOCATION_ID}/warnings.json"


@pytest.fixture
def client(hass):
    return WillyWeatherClient(async_get_clientsession(hass), API_KEY)


@pytest.mark.parametrize(
    ("status", "exc"),
    [
        (401, WillyWeatherAuthError),
        (403, WillyWeatherAccessError),
        (404, WillyWeatherNotFoundError),
        (429, WillyWeatherRateLimitError),
        (500, WillyWeatherServerError),
        (503, WillyWeatherServerError),
        (302, WillyWeatherResponseError),
    ],
)
async def test_http_errors_are_typed_and_never_leak_key(aioclient_mock, client, status, exc):
    aioclient_mock.get(WARNINGS, status=status)
    with pytest.raises(exc) as info:
        await client.async_get_warnings(LOCATION_ID)
    assert API_KEY not in str(info.value)
    assert "willyweather.com.au" not in str(info.value)


async def test_failed_warnings_never_look_like_empty(aioclient_mock, client):
    """Errors must raise; they must never come back as an empty list."""
    for payload in ({"error": "x"}, "nope", None, 5):
        aioclient_mock.clear_requests()
        aioclient_mock.get(WARNINGS, json=payload)
        with pytest.raises(WillyWeatherResponseError):
            await client.async_get_warnings(LOCATION_ID)


async def test_empty_list_is_a_valid_no_warnings(aioclient_mock, client):
    aioclient_mock.get(WARNINGS, json=[])
    assert await client.async_get_warnings(LOCATION_ID) == []


async def test_invalid_json(aioclient_mock, client):
    aioclient_mock.get(WARNINGS, text="<html>")
    with pytest.raises(WillyWeatherResponseError):
        await client.async_get_warnings(LOCATION_ID)


async def test_oversized_response(aioclient_mock, client, monkeypatch):
    monkeypatch.setattr("custom_components.willyweather_au.api.API_MAX_RESPONSE_BYTES", 10)
    aioclient_mock.get(WARNINGS, json=[{"a": "x" * 100}])
    with pytest.raises(WillyWeatherResponseError):
        await client.async_get_warnings(LOCATION_ID)


async def test_connection_errors_hide_url(aioclient_mock, client):
    aioclient_mock.get(WARNINGS, exc=aiohttp.ClientConnectionError(f"failed {API_KEY} {WARNINGS}"))
    with pytest.raises(WillyWeatherConnectionError) as info:
        await client.async_get_warnings(LOCATION_ID)
    assert API_KEY not in str(info.value)
    assert info.value.__cause__ is None
    assert info.value.__suppress_context__


async def test_timeout(aioclient_mock, client):
    aioclient_mock.get(WARNINGS, exc=TimeoutError())
    with pytest.raises(WillyWeatherConnectionError):
        await client.async_get_warnings(LOCATION_ID)


async def test_invalid_parameters_detected(aioclient_mock, client):
    aioclient_mock.get(
        f"{BASE}/locations/{LOCATION_ID}/weather.json",
        status=400,
        json={"error": {"code": "invalid-request-parameters"}},
    )
    with pytest.raises(WillyWeatherInvalidParametersError):
        await client.async_get_forecasts(LOCATION_ID, ["weather", "uv"])


async def test_search_parses_results(api, client):
    results = await client.async_search("Example Town")
    assert [r.label for r in results] == ["Example Town, VIC 3000"]
    assert results[0].id == LOCATION_ID


@pytest.mark.parametrize(
    "payload", [{"location": {"id": 1, "name": "A"}}, [{"id": 1, "name": "A"}, {"bad": 1}]]
)
async def test_search_tolerates_shapes(aioclient_mock, client, payload):
    aioclient_mock.get(f"{BASE}/search.json", json=payload)
    assert len(await client.async_search("A")) == 1


async def test_requests_do_not_follow_redirects(aioclient_mock, client):
    aioclient_mock.get(WARNINGS, status=302, headers={"Location": "https://evil.example/"})
    with pytest.raises(WillyWeatherResponseError):
        await client.async_get_warnings(LOCATION_ID)
    assert aioclient_mock.call_count == 1


@pytest.mark.parametrize("bad", ["", "  ", "a b", "a/b"])
async def test_rejects_malformed_keys(hass, bad):
    with pytest.raises(WillyWeatherAuthError):
        WillyWeatherClient(async_get_clientsession(hass), bad)
