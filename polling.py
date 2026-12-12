"""Refresh policy: what is pushed by the box, what is polled, and how often.

Pure logic (no Home Assistant, no network), unit tested in ``tests/``.

The Freebox pushes a few events over its WebSocket (``/api/vX/ws/event``):
LAN hosts becoming reachable or unreachable are documented. Home automation
events are not documented: the integration offers a few candidate names and
only relaxes home polling once the box has actually pushed one.

Everything else is polled by data group, each at the rate its data changes,
so the box only answers the requests that are useful.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

# ------------------------------------------------------------ push (events)

# Documented events: LAN host presence.
LAN_HOST_EVENTS: tuple[str, ...] = (
    "lan_host_l3addr_reachable",
    "lan_host_l3addr_unreachable",
)
# Undocumented candidates, registered one at a time: the box may refuse them.
HOME_VALUE_EVENT = "home_node_endpoint_value_changed"  # sensor triggers...
HOME_EVENT_CANDIDATES: tuple[str, ...] = (
    HOME_VALUE_EVENT,
    "home_node_status_changed",
    "home_alarm_state_changed",
)

# ------------------------------------------------------- polling intervals (s)
# Defaults of the polling options (see validation.py for their bounds).

# Home nodes: one request for the whole list (plus the alarm detail).
HOME_INTERVAL_ALARM = 10  # alarm sensors present: motion, door
HOME_INTERVAL_IDLE = 60  # only shutters and the like
HOME_INTERVAL_PUSHED = 300  # the box pushes home events: safety net only
# The alarm state is read from the alarm node detail: one more request, made
# at most this often, and at once when a sensor of the alarm changes.
ALARM_DETAIL_INTERVAL = 30
# LAN hosts
HOSTS_INTERVAL = 30
HOSTS_INTERVAL_PUSHED = 600  # presence is pushed: full list as a safety net
# Router
SYSTEM_INTERVAL = 120  # temperatures, fans, connection, reachability of the box
LAN_PORTS_INTERVAL = 120  # switch ports, plus the traffic of the watched ones
CALLS_INTERVAL = 300
WIFI_INTERVAL = 300
STORAGE_INTERVAL = 1800

# Node categories whose events must be seen quickly
ALARM_CATEGORIES = frozenset({"alarm", "pir", "dws", "kfb"})

# WebSocket reconnection delays (s)
RECONNECT_INITIAL = 5
RECONNECT_MAX = 300


def home_interval(
    categories: Iterable[Any], home_pushed: bool, base: int = HOME_INTERVAL_ALARM
) -> int:
    """Return the polling interval of the home nodes list.

    ``base`` (the user option) applies while alarm sensors are present. The
    list is polled more slowly without them, or when the box pushes home
    events, but never faster than ``base``.
    """
    if home_pushed:
        return max(base, HOME_INTERVAL_PUSHED)
    if any(category in ALARM_CATEGORIES for category in categories):
        return base
    return max(base, HOME_INTERVAL_IDLE)


def hosts_interval(lan_pushed: bool, base: int = HOSTS_INTERVAL) -> int:
    """Return the polling interval of the LAN hosts list.

    ``base`` (the user option) applies unless presence is pushed: the full
    list is then only a safety net, never polled faster than ``base``.
    """
    return max(base, HOSTS_INTERVAL_PUSHED) if lan_pushed else base


@dataclass
class Backoff:
    """Exponential reconnection delay: initial, x2 at each failure, capped."""

    initial: float = RECONNECT_INITIAL
    maximum: float = RECONNECT_MAX
    _next: float = field(init=False)

    def __post_init__(self) -> None:
        """Start at the initial delay."""
        self._next = self.initial

    def next(self) -> float:
        """Delay before the next attempt."""
        delay = self._next
        self._next = min(self.maximum, self._next * 2)
        return delay

    def reset(self) -> None:
        """Back to the initial delay (after a successful connection)."""
        self._next = self.initial


def ws_event_url(base_url: str) -> str:
    """WebSocket event URL from the HTTP API base URL (``https://h:p/api/v6/``)."""
    url = urljoin(base_url if base_url.endswith("/") else base_url + "/", "ws/event")
    parts = urlsplit(url)
    scheme = {"https": "wss", "http": "ws"}.get(parts.scheme, parts.scheme)
    return urlunsplit(parts._replace(scheme=scheme))


# ------------------------------------------------------ WebSocket messages

MSG_REGISTER = "register"
MSG_LAN_HOST = "lan_host"
MSG_HOME = "home"
MSG_OTHER = "other"


def classify_message(message: Any) -> str | None:
    """Kind of a WebSocket message, None when it is not usable.

    * ``register``: answer to a registration;
    * ``lan_host``: a LAN host notification;
    * ``home``: a home automation notification;
    * ``other``: any other notification.
    """
    if not isinstance(message, Mapping):
        return None
    action = message.get("action")
    if action == "register":
        return MSG_REGISTER
    if action != "notification":
        return None
    source = str(message.get("source") or "")
    event = str(message.get("event") or "")
    if source == "lan_host" or event.startswith("lan_host"):
        return MSG_LAN_HOST
    if source.startswith("home") or event.startswith("home"):
        return MSG_HOME
    return MSG_OTHER


def event_node_id(result: Any) -> int | None:
    """Home node id carried by a home notification, if any.

    ``id`` is only trusted when the payload is not an endpoint value (no
    ``value``): there it would rather be the endpoint id.
    """
    if not isinstance(result, Mapping):
        return None
    keys = ("node_id",) if "value" in result else ("node_id", "id")
    for key in keys:
        value = result.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def host_mac(host: Any) -> str | None:
    """MAC address of a LAN host object."""
    if not isinstance(host, Mapping):
        return None
    l2ident = host.get("l2ident")
    if not isinstance(l2ident, Mapping):
        return None
    mac = l2ident.get("id")
    return mac if isinstance(mac, str) and mac else None
