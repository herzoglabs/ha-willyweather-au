"""The WillyWeather integration."""

from __future__ import annotations

from homeassistant.const import CONF_API_KEY, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import WillyWeatherAuthError, WillyWeatherClient
from .const import CONF_INCLUDE_WARNINGS, CONF_LOCATION_ID, CONF_LOCATION_NAME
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
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: WillyWeatherConfigEntry) -> bool:
    """Convert version-1 entries from another WillyWeather integration.

    Those stored ``station_id``/``station_name``. WillyWeather station IDs are
    location IDs, so they carry over. Entity unique IDs differ, so entities are
    recreated under standard Home Assistant names.
    """
    if entry.version > 2:
        return False
    if entry.version == 1:
        data = dict(entry.data)
        try:
            location_id = int(data.pop("station_id"))
        except (KeyError, TypeError, ValueError):
            _LOGGER.error("Cannot migrate: configuration has no usable station ID")
            return False
        data[CONF_LOCATION_ID] = location_id
        data[CONF_LOCATION_NAME] = data.pop("station_name", f"Location {location_id}")
        hass.config_entries.async_update_entry(
            entry, data=data, unique_id=str(location_id), version=2
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WillyWeatherConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_options_updated(hass: HomeAssistant, entry: WillyWeatherConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


def _prune_stale_entities(hass: HomeAssistant, entry: WillyWeatherConfigEntry) -> None:
    """Remove registry entries for sensors the current options no longer create."""
    registry = er.async_get(hass)
    expected = entry.runtime_data.expected_unique_ids
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id not in expected:
            _LOGGER.debug("Removing entity no longer provided: %s", entity.entity_id)
            registry.async_remove(entity.entity_id)
