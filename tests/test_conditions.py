"""Condition mapping, including every code seen in live data."""

import pytest

from custom_components.willyweather_au.conditions import condition_from_code


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        # every code observed from the live API across 24 Australian locations
        ("fine", "sunny"),
        ("mostly-fine", "sunny"),
        ("partly-cloudy", "partlycloudy"),
        ("mostly-cloudy", "cloudy"),
        ("cloudy", "cloudy"),
        ("shower-or-two", "rainy"),
        ("showers-rain", "rainy"),
        ("chance-shower-fine", "rainy"),
        ("chance-shower-cloud", "rainy"),
        ("chance-thunderstorm-fine", "lightning"),
        ("chance-thunderstorm-cloud", "lightning"),
        ("chance-thunderstorm-showers", "lightning-rainy"),
        ("thunderstorm", "lightning-rainy"),
        ("fog", "fog"),
        ("frost", "sunny"),
        ("wind", "windy"),
        # codes not yet seen are still understood
        ("heavy-showers-rain", "pouring"),
        ("drizzle", "rainy"),
        ("light-snow", "snowy"),
        ("snow-and-rain", "snowy-rainy"),
        ("hail", "hail"),
        ("dust", "exceptional"),
        ("overcast", "cloudy"),
        ("high-cloud", "partlycloudy"),
    ],
)
def test_known_and_unseen_codes(code, expected):
    assert condition_from_code(code) == expected


@pytest.mark.parametrize("code", [None, "", "totally-new-thing"])
def test_unknown_codes_return_none(code):
    assert condition_from_code(code) is None


OFFICIAL_CODES = (
    "fine mostly-fine high-cloud partly-cloudy mostly-cloudy cloudy overcast shower-or-two "
    "chance-shower-fine chance-shower-cloud drizzle few-showers showers-rain heavy-showers-rain "
    "chance-thunderstorm-fine chance-thunderstorm-cloud chance-thunderstorm-showers thunderstorm "
    "chance-snow-fine chance-snow-cloud snow-and-rain light-snow snow heavy-snow wind frost fog hail dust"
).split()


@pytest.mark.parametrize("code", OFFICIAL_CODES)
def test_every_documented_code_is_understood(code):
    assert condition_from_code(code) in {
        "sunny",
        "partlycloudy",
        "cloudy",
        "rainy",
        "pouring",
        "lightning",
        "lightning-rainy",
        "snowy",
        "snowy-rainy",
        "windy",
        "fog",
        "hail",
        "exceptional",
    }


def test_documented_codes_count():
    assert len(OFFICIAL_CODES) == 29


@pytest.mark.parametrize(
    ("code", "overlay", "expected"),
    [
        ("partly-cloudy", "wind", "windy-variant"),
        ("fine", "wind", "windy"),
        ("fine", "fog", "fog"),
        ("cloudy", "hail", "hail"),
        ("showers-rain", "wind", "rainy"),
        ("thunderstorm", "hail", "lightning-rainy"),
        ("fine", None, "sunny"),
        ("fine", "frost", "sunny"),
    ],
)
def test_overlay_refines_condition(code, overlay, expected):
    assert condition_from_code(code, overlay) == expected
