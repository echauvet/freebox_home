# `box/`: everything that talks to the Freebox

One HTTPS session and one request lock, shared by every module here: the box
never receives two requests at once. Decisions (intervals, node reading,
health) live in [`../logic/`](../logic); the Freebox OS requests themselves
in [`../api/`](../api). This folder drives them and keeps the state.

| File | Contents | Tests |
|---|---|---|
| [`session.py`](session.py) | The HTTP session to the box: TLS, keep-alive, 0.25 s pacing; opening the client without blocking Home Assistant | `tests/ha/test_session.py` |
| [`connect.py`](connect.py) | Client creation and token file location, system config check, hosts list, logout and close, error groups | `tests/ha/test_connect.py` |
| [`router.py`](router.py) | `FreeboxRouter`: one polling loop per data group, availability of the box, hosts, system, calls, storage, LAN ports, Wi-Fi, refused WebSocket events | `tests/ha/test_router.py` |
| [`home.py`](home.py) | `FreeboxHome` (`router.home`): home automation nodes, alarm, home permission, commands, fast refresh after a command or an outside move, io-homecontrol health and automatic reboot | `tests/ha/test_home.py` |
| [`events.py`](events.py) | WebSocket listener: registration, refusals, reconnection, dispatch to the router | `tests/ha/test_events.py` |
| [`features.py`](features.py) | Optional API groups (settings, line, downloads, players), fetched only while one of their entities is enabled | `tests/ha/test_features.py` |

Data flow: a polling loop (or a pushed event) updates the state, the router
compares a snapshot before and after, and publishes the changed topics
([`../logic/pubsub.py`](../logic/pubsub.py)); only the entities subscribed to
them write their state.
