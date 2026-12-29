"""Translate WillyWeather weather codes into Home Assistant conditions.

WillyWeather's documented ``precisCode`` values are hyphenated phrases such as
``chance-shower-cloud`` or ``mostly-fine``. Rather than keep a fixed lookup table
that goes stale whenever a code is added, the code is read word by word, most
severe weather first. A code the rules cannot interpret returns ``None`` (shown as
"unknown") and is logged once so it can be reported.

Entries may also carry a ``precisOverlayCode`` (wind, frost, fog, hail) that adds
a second level of detail; it refines the result where Home Assistant has a
matching condition.
"""

from __future__ import annotations

from .redact import get_logger

_LOGGER = get_logger(__name__)
_WARNED: set[str] = set()

_RAIN_WORDS = frozenset({"shower", "showers", "rain", "drizzle", "wet"})
_CLOUD_WORDS = frozenset({"cloudy", "cloud", "overcast"})
_CLEAR_WORDS = frozenset({"fine", "clear", "sunny", "frost"})
_HAZE_WORDS = frozenset({"dust", "smoke", "haze", "ash"})


def _base_condition(code: str) -> str | None:
    words = frozenset(code.lower().split("-"))
    wet = bool(words & _RAIN_WORDS)

    if words & {"thunderstorm", "thunderstorms", "storm"}:
        # A bare "thunderstorm" forecast in practice comes with showers.
        return "lightning-rainy" if wet or "chance" not in words else "lightning"
    if "hail" in words:
        return "hail"
    if "snow" in words:
        return "snowy-rainy" if wet else "snowy"
    if "fog" in words:
        return "fog"
    if wet:
        return "pouring" if "heavy" in words else "rainy"
    if words & _HAZE_WORDS:
        return "exceptional"
    if "wind" in words or "windy" in words:
        return "windy"
    if words & {"partly", "high"}:
        return "partlycloudy"
    if words & _CLOUD_WORDS:
        return "cloudy"
    if words & _CLEAR_WORDS:
        return "sunny"  # the weather entity flips this to clear-night after dark
    return None


def condition_from_code(code: str | None, overlay: str | None = None) -> str | None:
    """Return the Home Assistant weather condition for a code (and overlay)."""
    if not code:
        return None
    condition = _base_condition(code)
    if condition is None:
        if code not in _WARNED:
            _WARNED.add(code)
            _LOGGER.warning("Unrecognised WillyWeather weather code %r; please report it", code)
        return None
    if overlay in ("fog", "hail") and condition in {"sunny", "partlycloudy", "cloudy"}:
        return overlay
    if overlay == "wind":
        if condition == "sunny":
            return "windy"
        if condition in {"partlycloudy", "cloudy"}:
            return "windy-variant"
    return condition
