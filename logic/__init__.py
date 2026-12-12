"""Pure logic of the integration: no Home Assistant, no network, no clock.

These modules read Freebox data and decide what to do with it; the modules
at the root of the integration only adapt their results to Home Assistant.
Everything here is unit tested by ``tests/`` without Home Assistant.

* :mod:`.nodes`: Freebox Home node JSON (endpoints, positions, states).
* :mod:`.polling`: what is pushed, what is polled and how often.
* :mod:`.fast_refresh`: when to stop following a device after a command.
* :mod:`.health`: io-homecontrol hang detection, when to reboot the box.
* :mod:`.validation`: option keys, bounds, defaults and their validation.
* :mod:`.pubsub`: notifications from the router to the entities.
* :mod:`.utilities`: small helpers (identifiers, reboot schedule, models).
"""
