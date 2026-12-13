"""Topic based notifications from the router to the entities.

Entities subscribe to the topics they read (a node, a host, router sensors);
the router publishes only topics whose snapshot changed, so entities write
their state only when there is something new.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
import logging
from typing import Any

_LOGGER = logging.getLogger(__name__)

# Topics
TOPIC_AVAILABILITY = "availability"  # the box became reachable / unreachable
TOPIC_SYSTEM = "system"  # temperatures, fans, connection
TOPIC_CALLS = "calls"
TOPIC_WIFI = "wifi"
TOPIC_STORAGE = "storage"
TOPIC_LAN_PORTS = "lan_ports"  # LAN switch ports: link, speed, traffic
TOPIC_HOST_LIST = "host_list"  # a new LAN host appeared
TOPIC_NODE_LIST = "node_list"  # a new home node appeared
TOPIC_DISK_LIST = "disk_list"  # a new disk partition appeared
TOPIC_SETTINGS = "settings"  # optional settings, Wi-Fi BSS, filters, forwards
TOPIC_LINE = "line"  # xDSL / FTTH details
TOPIC_DOWNLOADS = "downloads"


def node_topic(node_id: int) -> str:
    """Topic of one home node."""
    return f"node:{node_id}"


def player_topic(player_id: object) -> str:
    """Topic of one Freebox Player."""
    return f"player:{player_id}"


def host_topic(mac: str) -> str:
    """Topic of one LAN host (the router itself included)."""
    return f"host:{mac}"


def changed_keys(before: Mapping[str, Any], after: Mapping[str, Any]) -> set[str]:
    """Keys added, removed or whose value differs between two snapshots."""
    return {
        key
        for key in before.keys() | after.keys()
        if key not in before or key not in after or before[key] != after[key]
    }


Listener = Callable[[], None]


class PubSub:
    """Synchronous topic dispatcher (runs in the event loop)."""

    def __init__(self) -> None:
        """Start without listeners."""
        self._listeners: dict[str, list[Listener]] = {}

    def subscribe(self, topic: str, listener: Listener) -> Callable[[], None]:
        """Call ``listener`` on each publication of ``topic``; returns the unsubscribe."""
        listeners = self._listeners.setdefault(topic, [])
        listeners.append(listener)

        def _unsubscribe() -> None:
            if listener in listeners:
                listeners.remove(listener)
            if not listeners and self._listeners.get(topic) is listeners:
                del self._listeners[topic]

        return _unsubscribe

    def publish(self, *topics: str) -> None:
        """Notify the listeners of ``topics``; each listener at most once."""
        self.publish_all(topics)

    def publish_all(self, topics: Iterable[str]) -> None:
        """Same as :meth:`publish`, from an iterable."""
        # By equality: one method subscribed twice gives two equal bound methods.
        called: set[Listener] = set()
        for topic in topics:
            # Copy: a listener may unsubscribe while being called.
            for listener in list(self._listeners.get(topic, ())):
                if listener in called:
                    continue
                called.add(listener)
                try:
                    listener()
                except Exception:
                    _LOGGER.exception("Error in listener of %s", topic)

    def topics(self) -> list[str]:
        """Topics that currently have listeners (diagnostics)."""
        return sorted(self._listeners)
