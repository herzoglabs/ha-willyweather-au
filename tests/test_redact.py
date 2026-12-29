"""Log redaction."""

from __future__ import annotations

import logging

from custom_components.willyweather_au.redact import get_logger, redact, register_secret

KEY = "TOPSECRETKEY99"


def test_redacts_key_and_urls(caplog):
    register_secret(KEY)
    log = get_logger("custom_components.willyweather_au.test")
    with caplog.at_level(logging.DEBUG, logger=log.name):
        log.debug("calling https://api.willyweather.com.au/v2/%s/search.json", KEY)
        log.debug("key is %s", KEY)
        log.error("failure", exc_info=RuntimeError(f"url had {KEY}"))
    assert KEY not in caplog.text
    assert "***" in caplog.text


def test_url_pattern_masks_unknown_keys():
    assert "abc123" not in redact(
        "GET https://api.willyweather.com.au/v2/abc123/locations/1/weather.json"
    )
