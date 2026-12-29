from custom_components.willyweather_au.estimate import describe, monthly_requests


def test_default_estimate_is_reasonable():
    n = monthly_requests({})
    assert 6000 < n < 7000


def test_once_a_day_is_tiny_and_every_minute_is_large():
    daily = {
        "observation_interval": 1440,
        "forecast_interval": 1440,
        "warnings_interval": 1440,
        "quiet_hours": False,
    }
    assert monthly_requests(daily) == 90
    busy = {"observation_interval": 1, "quiet_hours": False}
    assert monthly_requests(busy) > 43000


def test_warnings_off_and_region_precis():
    base = {"quiet_hours": False, "include_warnings": False}
    assert monthly_requests({**base, "include_region_precis": True}) > monthly_requests(base)
    assert monthly_requests(base) < monthly_requests({"quiet_hours": False})


def test_describe_format():
    assert describe({}).startswith("6,") and "AUD $" in describe({})
