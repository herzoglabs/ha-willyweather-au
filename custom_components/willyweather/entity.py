"""Base entity shared by all platforms."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTRIBUTION, CONF_LOCATION_ID, CONF_LOCATION_NAME, DOMAIN, MANUFACTURER
from .coordinator import WillyWeatherConfigEntry, WillyWeatherCoordinator


def device_info(entry: WillyWeatherConfigEntry) -> DeviceInfo:
    """One device per configured location."""
    return DeviceInfo(
        entry_type=DeviceEntryType.SERVICE,
        identifiers={(DOMAIN, str(entry.data[CONF_LOCATION_ID]))},
        manufacturer=MANUFACTURER,
        name=entry.data[CONF_LOCATION_NAME],
    )


class WillyWeatherEntity(CoordinatorEntity[WillyWeatherCoordinator]):
    """An entity backed by one coordinator.

    Unlike the stock behaviour, a failed poll does not make the entity
    unavailable straight away: the last good data keeps being shown until it is
    older than ``coordinator.stale_after``. After that the entity is
    unavailable, never a misleading "off" or "0".
    """

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(
        self,
        coordinator: WillyWeatherCoordinator,
        entry: WillyWeatherConfigEntry,
        key: str,
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.data[CONF_LOCATION_ID]}_{key}"
        self._attr_device_info = device_info(entry)
        entry.runtime_data.expected_unique_ids.add(self._attr_unique_id)

    @property
    def available(self) -> bool:
        """Available while the data is fresh enough to trust."""
        return self.coordinator.is_fresh
