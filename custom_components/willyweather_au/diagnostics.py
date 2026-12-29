"""Diagnostics with secrets and location details removed."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant

from .const import CONF_LOCATION_ID, CONF_LOCATION_NAME
from .coordinator import WillyWeatherConfigEntry, WillyWeatherCoordinator

TO_REDACT = {
    CONF_API_KEY,
    CONF_LOCATION_ID,
    CONF_LOCATION_NAME,
    "lat",
    "lng",
    "latitude",
    "longitude",
}


def _status(coordinator: WillyWeatherCoordinator | None) -> dict[str, Any] | None:
    if coordinator is None:
        return None
    return {
        "last_update_success": coordinator.last_update_success,
        "last_success": coordinator.last_success,
        "update_interval": str(coordinator.update_interval),
        "fresh": coordinator.is_fresh,
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: WillyWeatherConfigEntry
) -> dict[str, Any]:
    """Return diagnostics: configuration and coordinator health, never payloads."""
    runtime = entry.runtime_data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "observations": _status(runtime.observations),
        "forecast": {
            **(_status(runtime.forecast) or {}),
            "denied_forecast_types": sorted(runtime.forecast.denied_types),
        },
        "warnings": {
            **(_status(runtime.warnings) or {}),
            "active_warning_count": len((runtime.warnings.data or {}).get("warnings", []))
            if runtime.warnings
            else None,
        }
        if runtime.warnings
        else None,
    }
