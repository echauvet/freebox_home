# `logic/`: pure decisions

No Home Assistant, no network, no clock: every function here takes data and
returns a decision, and is unit tested in `tests/test_<module>.py` (run
without Home Assistant, in under a second).

| File | Decides |
|---|---|
| [`polling.py`](polling.py) | What is pushed and what is polled, every interval, WebSocket message kinds |
| [`pacing.py`](pacing.py) | Gap between two requests, keep-alive duration |
| [`nodes.py`](nodes.py) | Reading Freebox Home node JSON: endpoints, positions, states, labels; whether a cover is moving, and false positions |
| [`fast_refresh.py`](fast_refresh.py) | When to stop following a device after a command |
| [`health.py`](health.py) | When io-homecontrol looks hung, and whether the box may be rebooted |
| [`features.py`](features.py) | Reading the optional API groups' JSON |
| [`pubsub.py`](pubsub.py) | Topics, and which ones changed between two snapshots |
| [`validation.py`](validation.py) | Option keys, bounds, defaults, `sanitize_options` |
| [`utilities.py`](utilities.py) | Device identifiers, error texts, model names, reboot schedule |

Rule: any logic that reads Freebox data goes here, with its tests; the code in
[`../box/`](../box) and the platforms only call it.
