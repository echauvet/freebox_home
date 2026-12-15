# `api/`: the Freebox OS API, built into the integration

The integration talks to the box through this folder only. It replaces the
`freebox-api` library (PyPI): there is no dependency on it any more, and no
Home Assistant code here, only `aiohttp`.

Only what the integration uses is here: about 60 calls, each one request,
each one tested.

| File | Contents |
|---|---|
| [`client.py`](client.py) | `FreeboxClient`: token file, application authorization (front panel), `open()` / `close()`, permissions, event WebSocket, Freebox CA certificates |
| [`access.py`](access.py) | Logged-in session: challenge login (HMAC-SHA1), `X-Fbx-App-Auth` header, expired session renewed once, error codes, non-JSON answers |
| [`endpoints.py`](endpoints.py) | The API calls, grouped as on the box (`system`, `lan`, `wifi`, `home`, `player`…) |
| [`errors.py`](errors.py) | `FreeboxError` and its subclasses; every refusal carries the box `error_code` |
| `freebox_certificates.pem` | The Freebox root certificates (HTTPS to the box) |

Tests: [`tests/test_api.py`](../tests/test_api.py), against a fake box served
locally. No Freebox is needed, so they hold for any model.

## How a request goes

```
FreeboxClient.open(session, host, port)    token file read (same format as
        │                                  freebox-api: saved tokens stay valid)
        ▼
client.wifi.get_bss()          endpoints.py: one method = one request
        │
        ▼
Access.request("get", "wifi/bss/")
        │  not logged in?  GET login/ → challenge
        │                  POST login/session/ {app_id, HMAC-SHA1(token, challenge)}
        ▼
https://host:port/api/v6/wifi/bss/   header X-Fbx-App-Auth: <session token>
        │
        ├─ success          → "result"
        ├─ auth_required    → log in again, send once more
        ├─ insufficient_rights → InsufficientPermissionsError
        ├─ other refusal    → HttpRequestError (error_code: "nodev"…)
        └─ not JSON         → aiohttp.ClientResponseError (box restarting)
```

## Add a call

1. Add the method to its group in `endpoints.py` (path from the Freebox OS
   documentation, `https://mafreebox.freebox.fr/doc`).
2. Add its row (verb, path, body) to `ENDPOINTS` in `tests/test_api.py`:
   `test_every_endpoint_tested` fails until you do.
3. The Home Assistant test mock (`tests/ha/conftest.py`) only accepts methods
   that exist here, so a typo in a call fails the tests.
