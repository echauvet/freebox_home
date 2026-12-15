"""Everything that talks to the box, on one session and one request lock.

:mod:`.session` and :mod:`.connect` (HTTP session, token, errors), :mod:`.router`
(polling loops, router state, availability), :mod:`.home` (home automation
nodes, alarm, commands, io-homecontrol health), :mod:`.events` (WebSocket),
:mod:`.features` (optional API groups). Decisions live in :mod:`..logic`; the
Freebox OS API client itself is in :mod:`..api`.
"""
