"""WillyWeather API client.

This is the only module that talks to the network. Design rules:

* The API key lives in the URL path (WillyWeather's design), so the URL is never
  logged, never put in an exception message and never chained into a traceback
  (``raise ... from None``).
* Redirects are not followed, so the key cannot be forwarded to another host.
* Responses are size-limited and parsed strictly. A malformed or failed response
  raises; it is never turned into "empty" data (that would, for example, make a
  failed warnings request look like "no warnings").
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import aiohttp

from .const import (
    API_BASE_URL,
    API_MAX_RESPONSE_BYTES,
    API_TIMEOUT,
    API_UNITS,
    FORECAST_DAYS,
)
from .redact import get_logger, register_secret

_LOGGER = get_logger(__name__)


class WillyWeatherError(Exception):
    """Base error. Messages never contain the URL or API key."""


class WillyWeatherConnectionError(WillyWeatherError):
    """Network failure or timeout."""


class WillyWeatherAuthError(WillyWeatherError):
    """The API key is wrong or not enabled; check billing (HTTP 401)."""


class WillyWeatherAccessError(WillyWeatherError):
    """The key is valid but not enabled for the requested data (HTTP 403)."""


class WillyWeatherNotFoundError(WillyWeatherError):
    """The location does not exist (HTTP 404)."""


class WillyWeatherRateLimitError(WillyWeatherError):
    """Too many requests (HTTP 429)."""


class WillyWeatherServerError(WillyWeatherError):
    """WillyWeather had a server-side problem (HTTP 5xx)."""


class WillyWeatherInvalidParametersError(WillyWeatherError):
    """A requested forecast type is not enabled on this API key."""


class WillyWeatherResponseError(WillyWeatherError):
    """The response was not what the API documents."""


@dataclass(frozen=True, slots=True)
class Location:
    """A WillyWeather location returned by a search."""

    id: int
    name: str
    region: str | None
    state: str | None
    postcode: str | None
    timezone: str | None

    @property
    def label(self) -> str:
        """Human-readable name, e.g. 'Example Town, VIC 3000'."""
        tail = " ".join(p for p in (self.state, self.postcode) if p)
        return f"{self.name}, {tail}" if tail else self.name


def _parse_location(raw: Any) -> Location | None:
    if not isinstance(raw, dict) or raw.get("id") is None or not raw.get("name"):
        return None
    try:
        location_id = int(raw["id"])
    except (TypeError, ValueError):
        return None
    return Location(
        id=location_id,
        name=str(raw["name"]),
        region=raw.get("region"),
        state=raw.get("state"),
        postcode=str(raw["postcode"]) if raw.get("postcode") else None,
        timezone=raw.get("timeZone") or raw.get("timezone"),
    )


class WillyWeatherClient:
    """Minimal async client for the WillyWeather v2 API."""

    def __init__(self, session: aiohttp.ClientSession, api_key: str) -> None:
        api_key = api_key.strip()
        if not api_key or any(c.isspace() or c == "/" for c in api_key):
            raise WillyWeatherAuthError("Invalid API key format")
        self._session = session
        self._key = quote(api_key, safe="")
        register_secret(api_key)
        register_secret(self._key)

    async def _get(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        url = f"{API_BASE_URL}/{self._key}/{path}"
        try:
            async with asyncio.timeout(API_TIMEOUT):
                async with self._session.get(
                    url, params=params, headers=headers, allow_redirects=False
                ) as resp:
                    status = resp.status
                    raw = await resp.content.read(API_MAX_RESPONSE_BYTES + 1)
        except TimeoutError:
            raise WillyWeatherConnectionError("Request timed out") from None
        except aiohttp.ClientError as err:
            # Only the exception class: its text may contain the URL.
            raise WillyWeatherConnectionError(f"Connection failed ({type(err).__name__})") from None

        if status == 401:
            raise WillyWeatherAuthError("API key rejected")
        if status == 403:
            raise WillyWeatherAccessError("API key not enabled for the requested data")
        if status == 404:
            raise WillyWeatherNotFoundError("Location not found")
        if status == 429:
            raise WillyWeatherRateLimitError("Rate limit reached")
        if status >= 500:
            raise WillyWeatherServerError(f"Server error (HTTP {status})")
        if status == 400:
            if b"invalid-request-parameters" in raw[:4096]:
                raise WillyWeatherInvalidParametersError(
                    "Forecast type not enabled on this API key"
                )
            raise WillyWeatherResponseError("Bad request (HTTP 400)")
        if status != 200:
            raise WillyWeatherResponseError(f"Unexpected response (HTTP {status})")
        if len(raw) > API_MAX_RESPONSE_BYTES:
            raise WillyWeatherResponseError("Response too large")
        try:
            return json.loads(raw)
        except ValueError:
            raise WillyWeatherResponseError("Response was not valid JSON") from None

    async def async_search(self, query: str, limit: int = 10) -> list[Location]:
        """Search locations by place name or postcode."""
        payload = await self._get("search.json", params={"query": query.strip(), "limit": limit})
        if isinstance(payload, dict):
            payload = payload.get("locations") or payload.get("location") or []
            if isinstance(payload, dict):
                payload = [payload]
        if not isinstance(payload, list):
            raise WillyWeatherResponseError("Unexpected search response")
        return [loc for raw in payload if (loc := _parse_location(raw))]

    async def async_get_observations(self, location_id: int) -> dict[str, Any]:
        """Return ``{"location": {...}, "observations": {...}}``."""
        payload = await self._get(
            f"locations/{int(location_id)}/weather.json",
            params={"observational": "true", "units": API_UNITS},
        )
        observational = _expect_dict(payload).get("observational")
        if not isinstance(observational, dict):
            raise WillyWeatherResponseError("No observational data in response")
        observations = observational.get("observations")
        return {
            "location": payload.get("location") or {},
            "observations": observations if isinstance(observations, dict) else {},
        }

    async def async_get_forecasts(
        self, location_id: int, types: list[str], days: int = FORECAST_DAYS
    ) -> dict[str, Any]:
        """Return ``{"location": {...}, "forecasts": {type: {...}}}``."""
        payload = await self._get(
            f"locations/{int(location_id)}/weather.json",
            params={"forecasts": ",".join(types), "days": days, "units": API_UNITS},
        )
        forecasts = _expect_dict(payload).get("forecasts")
        if not isinstance(forecasts, dict) or not forecasts:
            raise WillyWeatherResponseError("No forecast data in response")
        return {"location": payload.get("location") or {}, "forecasts": forecasts}

    async def async_get_region_precis(
        self, location_id: int, today: str, days: int = 1
    ) -> dict[str, Any]:
        """Return the regional forecast text (needs the Region Precis permission)."""
        payload = await self._get(
            f"locations/{int(location_id)}/weather.json",
            headers={
                "Content-Type": "application/json",
                "x-payload": json.dumps({"regionPrecis": True, "days": days, "startDate": today}),
            },
        )
        region = _expect_dict(payload).get("regionPrecis")
        return region if isinstance(region, dict) else {}

    async def async_get_warnings(self, location_id: int) -> list[dict[str, Any]]:
        """Return the active warnings. An empty list means none are active.

        Any failure raises; it is never reported as an empty list.
        """
        # verbose=false leaves out the long warning text, which is not used here.
        payload = await self._get(
            f"locations/{int(location_id)}/warnings.json", params={"verbose": "false"}
        )
        if not isinstance(payload, list):
            raise WillyWeatherResponseError("Unexpected warnings response")
        return [w for w in payload if isinstance(w, dict)]


def _expect_dict(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise WillyWeatherResponseError("Unexpected response format")
    return payload
