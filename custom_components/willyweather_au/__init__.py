"""The WillyWeather integration."""

from __future__ import annotations

from homeassistant.const import CONF_API_KEY, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import WillyWeatherAuthError, WillyWeatherClient
from .const import CONF_INCLUDE_WARNINGS
from .coordinator import (
    ForecastCoordinator,
    ObservationCoordinator,
    WarningsCoordinator,
    WillyWeatherConfigEntry,
    WillyWeatherRuntimeData,
)
from .redact import get_logger

_LOGGER = get_logger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.WEATHER, Platform.BINARY_SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: WillyWeatherConfigEntry) -> bool:
    """Set up WillyWeather from a config entry."""
    try:
        client = WillyWeatherClient(async_get_clientsession(hass), entry.data[CONF_API_KEY])
    except WillyWeatherAuthError:
        raise ConfigEntryNotReady("Stored API key is not usable; re-authenticate") from None

    observations = ObservationCoordinator(hass, entry, client)
    forecast = ForecastCoordinator(hass, entry, client)
    warnings = (
        WarningsCoordinator(hass, entry, client)
        if entry.options.get(CONF_INCLUDE_WARNINGS, True)
        else None
    )

    # Weather data must load for the entry to be useful; retried automatically.
    await observations.async_config_entry_first_refresh()
    await forecast.async_config_entry_first_refresh()
    # Warnings must not block setup (a key without Warnings access would
    # otherwise stop all weather); their entities simply start unavailable.
    if warnings:
        await warnings.async_refresh()

    entry.runtime_data = WillyWeatherRuntimeData(
        client=client, observations=observations, forecast=forecast, warnings=warnings
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _prune_stale_entities(hass, entry)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WillyWeatherConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _prune_stale_entities(hass: HomeAssistant, entry: WillyWeatherConfigEntry) -> None:
    """Remove registry entries for sensors the current options no longer create."""
    registry = er.async_get(hass)
    expected = entry.runtime_data.expected_unique_ids
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id not in expected:
            _LOGGER.debug("Removing entity no longer provided: %s", entity.entity_id)
            registry.async_remove(entity.entity_id)
