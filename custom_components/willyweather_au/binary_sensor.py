"""WillyWeather warning binary sensors.

A warning sensor is ``on`` only while a matching, unexpired warning exists,
``off`` only when the latest successful poll found none, and ``unavailable``
whenever the data is missing or too old. A failed request is never ``off``.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import (
    CONF_WARNING_TYPES,
    DEFAULT_WARNING_TYPES,
    WARNING_TYPES,
    classification_of,
)
from .coordinator import WillyWeatherConfigEntry, WillyWeatherCoordinator
from .entity import WillyWeatherEntity
from .parsing import parse_utc

PARALLEL_UPDATES = 0

ANY_WARNING = "any"


def active_warnings(warnings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Warnings that have not expired. One with no expiry is treated as active."""
    now = dt_util.utcnow()
    active = []
    for warning in warnings:
        expiry = parse_utc(warning.get("expireDateTime"))
        if expiry is None or expiry > now:
            active.append(warning)
    return active


def classification(warning: dict[str, Any]) -> str | None:
    """The warning's classification (e.g. 'storm'), if present."""
    wtype = warning.get("warningType")
    return wtype.get("classification") if isinstance(wtype, dict) else None


def summarise(warning: dict[str, Any]) -> dict[str, Any]:
    """Compact, attribute-friendly view of a warning."""
    wtype = warning.get("warningType")
    levels = wtype.get("warningSeverityLevels") if isinstance(wtype, dict) else None
    return {
        "code": warning.get("code"),
        "name": warning.get("name"),
        "warning_type": wtype.get("name") if isinstance(wtype, dict) else None,
        "severity_levels": [lv.get("code") for lv in levels if isinstance(lv, dict)]
        if isinstance(levels, list)
        else None,
        "issue_time": warning.get("issueDateTime"),
        "expire_time": warning.get("expireDateTime"),
    }


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WillyWeatherConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up warning sensors."""
    coordinator = entry.runtime_data.warnings
    if coordinator is None:
        return
    selected = entry.options.get(CONF_WARNING_TYPES, DEFAULT_WARNING_TYPES)
    entities = [WillyWeatherWarningSensor(coordinator, entry, ANY_WARNING)]
    entities += [
        WillyWeatherWarningSensor(coordinator, entry, key)
        for key in WARNING_TYPES
        if key in selected
    ]
    async_add_entities(entities)


class WillyWeatherWarningSensor(WillyWeatherEntity, BinarySensorEntity):
    """On while a matching warning is active."""

    _attr_translation_key = "warning"  # shows "Active" / "None" instead of "Unsafe" / "Safe"

    def __init__(
        self,
        coordinator: WillyWeatherCoordinator,
        entry: WillyWeatherConfigEntry,
        key: str,
    ) -> None:
        super().__init__(coordinator, entry, f"{key}_warning")
        self._key = key
        if key == ANY_WARNING:
            self._attr_name = "Any warning"
            self._attr_icon = "mdi:alert"
        else:
            label, icon = WARNING_TYPES[key]
            self._attr_name = f"{label} warning"
            self._attr_icon = icon

    def _matching(self) -> list[dict[str, Any]]:
        warnings = active_warnings(self.coordinator.data["warnings"])
        if self._key == ANY_WARNING:
            return warnings
        target = classification_of(self._key)
        return [w for w in warnings if classification(w) == target]

    @property
    def is_on(self) -> bool:
        return bool(self._matching())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        matching = self._matching()
        return {
            "warning_count": len(matching),
            "warnings": [summarise(w) for w in matching],
            "last_successful_update": self.coordinator.last_success,
        }
