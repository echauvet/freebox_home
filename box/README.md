# `box/`: everything that talks to the Freebox

One HTTPS session and one request lock, shared by every module here: the box
never receives two requests at once. Decisions (intervals, node reading,
health) live in [`../logic/`](../logic); this folder does the I/O and keeps
the state.

| File | Contents | Tests |
|---|---|---|
| [`open_helper.py`](open_helper.py) | Opening the session without blocking Home Assistant; token request; 0.25 s pacing and keep-alive; non-JSON answers | `tests/ha/test_open_helper.py` |
| [`api.py`](api.py) | Client and token file, login check, logout, error classes | `tests/ha/test_api.py` |
| [`router.py`](router.py) | `FreeboxRouter`: one polling loop per data group, availability of the box, hosts, system, calls, storage, LAN ports, Wi-Fi, refused WebSocket events | `tests/ha/test_router.py` |
| [`home.py`](home.py) | `FreeboxHome` (`router.home`): home automation nodes, alarm, home permission, commands, fast refresh after a command, io-homecontrol health and automatic reboot | `tests/ha/test_home.py` |
| [`events.py`](events.py) | WebSocket listener: registration, refusals, reconnection, dispatch to the router | `tests/ha/test_events.py` |
| [`features.py`](features.py) | Optional API groups (settings, line, downloads, players), fetched only while one of their entities is enabled | `tests/ha/test_features.py` |

Data flow: a polling loop (or a pushed event) updates the state, the router
compares a snapshot before and after, and publishes the changed topics
([`../logic/pubsub.py`](../logic/pubsub.py)); only the entities subscribed to
them write their state.
