# Security design

| Risk | How it is handled | Where |
|---|---|---|
| API key appears in logs (WillyWeather puts it in the URL path) | URLs and raw exception text are never logged; errors carry only a status or class name; raised `from None` so tracebacks hold no URL; a log filter masks the key and any `api.willyweather.com.au/v2/<key>/` URL | `api.py`, `redact.py`, `tests/test_redact.py` |
| Key forwarded to another host | Redirects are not followed; only `api.willyweather.com.au` is contacted over verified HTTPS | `api.py` |
| Location privacy | Location is chosen by suburb/postcode search; Home Assistant's home coordinates are never read, sent or stored; the location's own coordinates in API responses are not kept | `config_flow.py` |
| Failed request mistaken for "no warnings" | Warnings raise on any failure or malformed payload; sensors become `unavailable`, never `off` | `api.py`, `coordinator.py`, `binary_sensor.py`, `tests/test_warnings.py` |
| Stale data trusted indefinitely | Data older than 3 polling intervals makes entities `unavailable` | `coordinator.py`, `entity.py` |
| Hostile or oversized responses | 5 MB cap, strict type checks, 15 s timeout | `api.py` |
| Over-spending the paid API | Per-data-type intervals (1 minute to once a day), overnight slow-down, exponential backoff on failures, optional types probed once, a live monthly-cost estimate | `coordinator.py`, `estimate.py` |
| Diagnostics leak | Redacted configuration and coordinator health only; no API payloads | `diagnostics.py` |
| Supply chain | No runtime dependencies (CI enforces); GitHub Actions pinned by commit SHA; Dependabot; secret scanning | `.github/` |

Weather codes are read from WillyWeather's documented list and interpreted by rule (`conditions.py`);
unknown future codes degrade to "unknown" rather than failing.
Warning times are UTC per the API documentation; forecast times are in the location's local zone.
