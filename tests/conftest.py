"""Shared fixtures."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.willyweather_au.const import (
    API_BASE_URL,
    CONF_LOCATION_ID,
    CONF_LOCATION_NAME,
    DOMAIN,
)

API_KEY = "FAKE-TEST-KEY-not-real"
LOCATION_ID = 4950
BASE = f"{API_BASE_URL}/{API_KEY}"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Allow loading custom_components."""


@pytest.fixture(autouse=True)
async def _melbourne_time_zone(hass) -> None:
    await hass.config.async_set_time_zone("Australia/Melbourne")


def _day(offset: int, entries: list[dict[str, Any]]) -> dict[str, Any]:
    date = (dt_util.now() + timedelta(days=offset)).strftime("%Y-%m-%d")
    return {"dateTime": f"{date} 00:00:00", "entries": entries}


def forecast_payload() -> dict[str, Any]:
    """A small but realistic forecast response covering today and tomorrow."""

    def stamp(offset: int, hhmm: str) -> str:
        return f"{(dt_util.now() + timedelta(days=offset)).strftime('%Y-%m-%d')} {hhmm}:00"

    days = range(2)
    return {
        "location": {"id": LOCATION_ID, "name": "Example Town", "timeZone": "Australia/Melbourne"},
        "forecasts": {
            "weather": {
                "days": [
                    _day(
                        d,
                        [
                            {
                                "dateTime": stamp(d, "00:00"),
                                "precisCode": "fine",
                                "precis": "Sunny.",
                                "min": 14,
                                "max": 26,
                            }
                        ],
                    )
                    for d in days
                ]
            },
            "precis": {
                "days": [
                    _day(
                        d,
                        [
                            {"dateTime": stamp(d, f"{h:02d}:00"), "precisCode": "fine"}
                            for h in (0, 6, 12, 18)
                        ],
                    )
                    for d in days
                ]
            },
            "temperature": {
                "days": [
                    _day(
                        d,
                        [
                            {"dateTime": stamp(d, f"{h:02d}:00"), "temperature": 15 + h // 2}
                            for h in range(24)
                        ],
                    )
                    for d in days
                ]
            },
            "rainfall": {
                "days": [
                    _day(
                        d,
                        [
                            {
                                "dateTime": stamp(d, "00:00"),
                                "startRange": 1,
                                "endRange": 5,
                                "probability": 40,
                            }
                        ],
                    )
                    for d in days
                ]
            },
            "rainfallprobability": {
                "days": [
                    _day(
                        d,
                        [
                            {"dateTime": stamp(d, f"{h:02d}:00"), "probability": 30}
                            for h in (0, 3, 6, 9, 12, 15, 18, 21)
                        ],
                    )
                    for d in days
                ]
            },
            "sunrisesunset": {
                "days": [
                    _day(
                        d,
                        [
                            {
                                "firstLightDateTime": stamp(d, "05:30"),
                                "riseDateTime": stamp(d, "06:00"),
                                "setDateTime": stamp(d, "20:00"),
                                "lastLightDateTime": stamp(d, "20:30"),
                            }
                        ],
                    )
                    for d in days
                ]
            },
            "uv": {
                "days": [
                    _day(
                        d,
                        [
                            {"dateTime": stamp(d, f"{h:02d}:00"), "index": 6, "scale": "high"}
                            for h in range(7, 20)  # the API lists UV for daylight hours only
                        ],
                    )
                    for d in days
                ]
            },
            "moonphases": {
                "days": [
                    _day(
                        d,
                        [
                            {
                                "phase": "full",
                                "riseDateTime": stamp(d, "18:00"),
                                "setDateTime": stamp(d, "06:00"),
                            }
                        ],
                    )
                    for d in days
                ]
            },
            "wind": {
                "days": [
                    _day(
                        d,
                        [
                            {"dateTime": stamp(d, "09:00"), "speed": 10, "direction": 180},
                            {"dateTime": stamp(d, "15:00"), "speed": 25, "direction": 200},
                        ],
                    )
                    for d in days
                ]
            },
        },
    }


def observation_payload() -> dict[str, Any]:
    return {
        "location": {"id": LOCATION_ID, "name": "Example Town", "timeZone": "Australia/Melbourne"},
        "observational": {
            "observations": {
                "temperature": {"temperature": 21.5, "apparentTemperature": 20.1},
                "humidity": {"percentage": 55},
                "pressure": {"pressure": 1012.3},
                "wind": {"speed": 12, "gustSpeed": 20, "direction": 190, "directionText": "S"},
                "cloud": {"oktas": 4},
                "rainfall": {"lastHourAmount": 0, "todayAmount": 1.2, "since9AMAmount": 0.4},
                "dewPoint": {"temperature": 11},
            }
        },
    }


def warning(
    classification: str = "storm", expires_in: timedelta | None = timedelta(hours=2)
) -> dict[str, Any]:
    now = dt_util.utcnow()
    w: dict[str, Any] = {
        "code": "SVSW",
        "name": "Severe Thunderstorm Warning",
        "warningType": {"name": "Storm", "classification": classification},
        "issueDateTime": (now - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S"),
    }
    if expires_in is not None:
        w["expireDateTime"] = (now + expires_in).strftime("%Y-%m-%d %H:%M:%S")
    return w


@pytest.fixture
def mock_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id=str(LOCATION_ID),
        title="Example Town, VIC 3000",
        data={
            "api_key": API_KEY,
            CONF_LOCATION_ID: LOCATION_ID,
            CONF_LOCATION_NAME: "Example Town",
        },
        options={"include_warnings": True},
    )


@pytest.fixture
def api(aioclient_mock):
    """Register healthy responses for every endpoint; returns the mocker."""
    aioclient_mock.get(f"{BASE}/locations/{LOCATION_ID}/warnings.json", json=[])
    aioclient_mock.get(
        f"{BASE}/locations/{LOCATION_ID}/weather.json", side_effect=_weather_response
    )
    aioclient_mock.get(
        f"{BASE}/search.json",
        json=[
            {
                "id": LOCATION_ID,
                "name": "Example Town",
                "region": "Port Phillip",
                "state": "VIC",
                "postcode": "3000",
                "timeZone": "Australia/Melbourne",
            }
        ],
    )
    return aioclient_mock


async def _weather_response(method, url, data):
    from tests.helpers import json_response

    query = dict(url.query)
    if query.get("observational") == "true":
        return json_response(observation_payload())
    return json_response(forecast_payload())
