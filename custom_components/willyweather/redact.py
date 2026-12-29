"""Log hygiene: keep the API key out of every log record.

WillyWeather puts the API key in the URL path, so any message containing a
request URL would leak it. The client never logs URLs or raw exception text, and
this filter is a second line of defence for anything that slips through.
"""

from __future__ import annotations

import logging
import re

_KEYS: set[str] = set()
_URL_KEY = re.compile(r"(api\.willyweather\.com\.au/v\d+/)[^/\s'\"?]+")
REDACTED = "***"


def register_secret(secret: str) -> None:
    """Remember a secret so the log filter can mask it."""
    if secret:
        _KEYS.add(secret)


def redact(text: str) -> str:
    """Mask the API key (and any key-bearing WillyWeather URL) in ``text``."""
    for secret in _KEYS:
        text = text.replace(secret, REDACTED)
    return _URL_KEY.sub(rf"\1{REDACTED}", text)


class RedactingFilter(logging.Filter):
    """Mask secrets in log messages; drop tracebacks that mention them."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        redacted = redact(message)
        if redacted != message:
            record.msg = redacted
            record.args = None
        if record.exc_info and record.exc_info[1] is not None:
            exc_text = str(record.exc_info[1])
            if redact(exc_text) != exc_text:
                record.exc_info = None
                record.exc_text = None
        return True


def get_logger(name: str) -> logging.Logger:
    """Return a logger that masks secrets."""
    logger = logging.getLogger(name)
    if not any(isinstance(f, RedactingFilter) for f in logger.filters):
        logger.addFilter(RedactingFilter())
    return logger
