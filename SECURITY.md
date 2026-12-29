# Security

## Reporting a vulnerability
Please report privately via GitHub's "Report a vulnerability" (Security tab), not a public issue.

## Design guarantees
* **Your API key is yours.** It is entered in Home Assistant's UI and stored only in
  the Home Assistant config entry. It is never in this code, and every user supplies their own.
* **Key never logged.** WillyWeather puts the key in the request URL path, so the client never
  logs URLs or raw exception text, raises errors `from None` (no URL in tracebacks), and a log
  filter masks the key and any `api.willyweather.com.au/v2/<key>/` URL as a second line of defence.
* **Key never forwarded.** Redirects are not followed; the only host contacted is
  `api.willyweather.com.au` over verified HTTPS. No telemetry, no other network calls.
* **No home coordinates.** Location is chosen by suburb/postcode search. Home Assistant's
  home coordinates are never read or sent.
* **Diagnostics are redacted** (key, location id/name, coordinates) and contain no API payloads.
* **Failures are never "all clear".** A failed warnings request makes the sensors `unavailable`.
* **Bounded input.** Responses are size-limited (5 MB), strictly typed and 15 s time-limited.
* **No runtime dependencies** beyond Home Assistant itself.

## Caveat
Debug-level logging of Home Assistant's own HTTP stack or a network proxy can still
see the URL. Do not share raw network captures; share Home Assistant diagnostics instead.
If you ever expose a key, rotate it at https://www.willyweather.com.au/info/api.html.
