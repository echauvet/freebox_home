"""Pure helpers interpreting Freebox Home node JSON.

A node has ``id``, ``label``, ``category``, ``type.inherit`` (``node::ios``...),
``props`` and ``show_endpoints`` (with values): ``slot`` endpoints are commands,
``signal`` endpoints report a ``value`` and its ``history``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from .utilities import truncate_string

Node = Mapping[str, Any]

# Category -> commercial model
CATEGORY_TO_MODEL: dict[str, str] = {
    "pir": "F-HAPIR01A",
    "camera": "F-HACAM01A",
    "dws": "F-HADWS01A",
    "kfb": "F-HAKFB01A",
    "alarm": "F-MSEC07A",
    "rts": "RTS",
    "iohome": "IOHome",
}

# Endpoints whose value is a secret (the alarm code): never logged nor exported
SECRET_ENDPOINTS = frozenset({"pin"})

# Categories of the covers with a position
POSITION_COVER_CATEGORIES = frozenset({"shutter", "opener"})

# Freebox alarm state -> Home Assistant AlarmControlPanelState value.
# "alarm1" is the full (away) mode, "alarm2" the partial (home) mode.
ALARM_STATES: dict[str, str] = {
    "alarm1_arming": "arming",
    "alarm2_arming": "arming",
    "alarm1_armed": "armed_away",
    "alarm2_armed": "armed_home",
    "alarm1_alert_timer": "triggered",
    "alarm2_alert_timer": "triggered",
    "alert": "triggered",
    "idle": "disarmed",
}

# Keyfob buttons, indexed by (value - 1) of the "pushed" endpoint; also the
# states of the "last action" sensor (translated in translations/*.json).
KEYFOB_BUTTONS: tuple[str, ...] = ("alarm_1_on", "alarm_off", "alarm_2_on", "not_used")


def as_text(value: Any) -> str | None:
    """``value`` as a stripped str (the box sends some as numbers), None if empty."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def find_endpoint_id(
    endpoints: Iterable[Mapping[str, Any]] | None, ep_type: str, name: str
) -> int | None:
    """Id of the first endpoint matching ``ep_type`` and ``name``, or None."""
    for endpoint in endpoints or []:
        if endpoint.get("name") == name and endpoint.get("ep_type") == ep_type:
            return endpoint.get("id")
    return None


def find_endpoint(
    node: Node | None, endpoint_id: int | None
) -> Mapping[str, Any] | None:
    """The ``show_endpoints`` entry with this id, or None."""
    if node is None or endpoint_id is None:
        return None
    endpoints: Iterable[Mapping[str, Any]] = node.get("show_endpoints") or []
    for endpoint in endpoints:
        if endpoint.get("id") == endpoint_id:
            return endpoint
    return None


def endpoint_value(node: Node | None, endpoint_id: int | None) -> Any:
    """Current value of an endpoint, or None."""
    endpoint = find_endpoint(node, endpoint_id)
    return None if endpoint is None else endpoint.get("value")


def with_signal_value(node: Node, endpoint_id: int, value: Any) -> dict[str, Any]:
    """Copy of ``node`` whose signal ``endpoint_id`` has ``value`` (added if absent)."""
    endpoints = [dict(ep) for ep in node.get("show_endpoints") or []]
    for endpoint in endpoints:
        if endpoint.get("id") == endpoint_id:
            endpoint["value"] = value
            break
    else:
        endpoints.append({"id": endpoint_id, "ep_type": "signal", "value": value})
    return {**node, "show_endpoints": endpoints}


def node_signature(node: Node | None) -> tuple[Any, ...]:
    """Hashable snapshot of the endpoint values, used to detect changes.

    Includes the last history entry: the keyfob "last action" lives there.
    """
    if not node:
        return ()
    return tuple(
        (ep.get("id"), repr(ep.get("value")), repr((ep.get("history") or [None])[-1]))
        for ep in node.get("show_endpoints") or []
    )


def signal_values(node: Node | None) -> dict[str, Any]:
    """Values reported by a node, by endpoint name, without secrets (for logs)."""
    return {
        str(ep.get("name")): ep.get("value")
        for ep in (node or {}).get("show_endpoints") or []
        if ep.get("ep_type") == "signal" and ep.get("name") not in SECRET_ENDPOINTS
    }


def is_io_homecontrol(node: Node | None) -> bool:
    """True for an io-homecontrol device (Somfy io, Velux...)."""
    if not node:
        return False
    return (node.get("type") or {}).get("inherit") == "node::ios"


def node_label(node: Node) -> str:
    """Display label of a node."""
    return truncate_string(str(node.get("label") or f"Node {node.get('id')}").strip())


def node_manufacturer_model(node: Node) -> tuple[str, str | None]:
    """``(manufacturer, model)`` of a node; Somfy for RTS and io-homecontrol."""
    inherit = (node.get("type") or {}).get("inherit")
    if inherit == "node::rts":
        return "Somfy", CATEGORY_TO_MODEL["rts"]
    if inherit == "node::ios":
        return "Somfy", CATEGORY_TO_MODEL["iohome"]
    category = as_text(node.get("category"))
    if category is None:
        return "Freebox SAS", None
    return "Freebox SAS", CATEGORY_TO_MODEL.get(category, category)


def node_firmware(node: Node) -> str | None:
    """Firmware version reported in the node properties."""
    return as_text((node.get("props") or {}).get("FwVersion"))


# ------------------------------------------------------------------ covers


def freebox_to_ha_position(value: Any) -> int | None:
    """Freebox position (0 open, 100 closed) -> HA position (0 closed, 100 open)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return max(0, min(100, 100 - round(value)))


def ha_to_freebox_position(position: int) -> int:
    """HA position (0 closed, 100 open) -> Freebox position (0 open, 100 closed)."""
    return 100 - max(0, min(100, int(position)))


def position_reached(current: int | None, target: int, tolerance: int = 1) -> bool:
    """True when ``current`` is within ``tolerance`` of ``target``."""
    return current is not None and abs(current - target) <= tolerance


def direct_endpoint_id(node: Node | None) -> int | None:
    """Id of the value to read directly, as the nodes are unreliable about it.

    The position of a cover, the state of an alarm (declared by its type, not
    always shown); None for other nodes.
    """
    if not node:
        return None
    if node.get("category") == "alarm":
        return find_endpoint_id(
            (node.get("type") or {}).get("endpoints"), "signal", "state"
        )
    if node.get("category") in POSITION_COVER_CATEGORIES:
        return find_endpoint_id(node.get("show_endpoints"), "signal", "position_set")
    return None


def cover_position(node: Node | None) -> int | None:
    """HA position of a cover node, None for other nodes or when unknown."""
    if not node or node.get("category") not in POSITION_COVER_CATEGORIES:
        return None
    endpoint_id = find_endpoint_id(node.get("show_endpoints"), "signal", "position_set")
    return freebox_to_ha_position(endpoint_value(node, endpoint_id))


# Fastest believable travel (points per second), with some slack (points): real
# io-homecontrol shutters were seen at 4 points per second. Faster is an echo:
# some boxes answer a command with a position the motor never had.
MAX_TRAVEL_SPEED = 10
TRAVEL_SLACK = 5


class Reaction(Enum):
    """How a device answered a command to move."""

    MOVED = "moved"
    IGNORED = "ignored"  # nothing changed
    # Only echoes, away from the target: a shutter was seen closed, as asked,
    # while the box kept reporting the 40 % of an earlier command.
    FALSE_POSITION = "false_position"


@dataclass
class CoverMotion:
    """Travel of a cover, from its commands and the positions it reports.

    Positions in Home Assistant scale (0 closed, 100 open); ``now`` is a
    monotonic time in seconds. The caller ends the travel (:meth:`finish`) when
    it stops following the node: a still cover reports nothing.
    """

    position: int | None = None
    direction: int = 0  # 1 opening, -1 closing, 0 still
    target: int | None = None
    travelled: bool = False  # moved for real since the command
    echoed: bool = False  # the position is an echo, not a measure
    misled: bool = False  # an echo was reported since the command
    _halted: bool = field(default=False, repr=False)
    _changed_at: float | None = field(default=None, repr=False)

    def command(self, now: float, target: int) -> None:
        """A move to ``target`` is requested."""
        self.finish()
        self.target = target
        self.travelled = False
        self.misled = False
        self._changed_at = now
        if self.position is not None and not position_reached(self.position, target):
            self.direction = 1 if target > self.position else -1

    def stop(self) -> None:
        """A stop is requested: the last positions reported are no new travel."""
        self.finish()
        self._halted = True

    def finish(self) -> None:
        """The travel is over."""
        self.direction = 0
        self.target = None
        self.echoed = False
        self._halted = False

    def update(self, now: float, position: int | None) -> None:
        """Record the position the node reports."""
        previous, self.position = self.position, position
        if position is None or previous is None or position == previous:
            return
        elapsed = None if self._changed_at is None else now - self._changed_at
        self._changed_at = now
        after_echo = self.echoed
        self.echoed = (
            elapsed is not None
            and abs(position - previous) > MAX_TRAVEL_SPEED * elapsed + TRAVEL_SLACK
        )
        self.misled = self.misled or self.echoed
        # A change from or to an echo tells nothing about the motor.
        if self.echoed or after_echo or self._halted:
            return
        self.travelled = True
        self.direction = 1 if position > previous else -1
        end = 100 if self.direction > 0 else 0
        if position == end or self.settled:
            self.direction = 0

    @property
    def settled(self) -> bool:
        """True once at the target, for real as far as can be told."""
        return (
            self.target is not None
            and not self.echoed
            and position_reached(self.position, self.target)
        )

    @property
    def reaction(self) -> Reaction | None:
        """How the device answered the command; None when it cannot be told.

        No position, or at the target without travel: already there, or an echo of the target,
        which a motor may still have followed.
        """
        if self.travelled:
            return Reaction.MOVED
        if (
            self.target is None
            or self.position is None
            or position_reached(self.position, self.target)
        ):
            return None
        return Reaction.FALSE_POSITION if self.misled else Reaction.IGNORED


# ----------------------------------------------------------------- sensors


def binary_state(value: Any, inverted: bool = False) -> bool | None:
    """Boolean state of a signal, None when unknown."""
    if value is None:
        return None
    return not value if inverted else bool(value)


def alarm_state(value: Any) -> str | None:
    """Home Assistant alarm state value for a Freebox alarm state, or None."""
    return ALARM_STATES.get(value) if isinstance(value, str) else None


def keyfob_last_action(endpoint: Mapping[str, Any] | None) -> str | None:
    """Last keyfob button pressed, from the history (the value is unreliable)."""
    if endpoint is None:
        return None
    history = endpoint.get("history") or []
    if not history:
        return None
    try:
        index = int(history[-1].get("value")) - 1
    except (AttributeError, TypeError, ValueError):
        return None
    return KEYFOB_BUTTONS[index] if 0 <= index < len(KEYFOB_BUTTONS) else None


def partition_free_percent(
    disk: Mapping[str, Any] | None, partition_id: Any
) -> float | None:
    """Free space of a partition in percent (0 for RAID members: total_bytes is 0)."""
    for partition in (disk or {}).get("partitions") or []:
        if partition.get("id") != partition_id:
            continue
        total = partition.get("total_bytes") or 0
        free = partition.get("free_bytes") or 0
        return round(free * 100 / total, 2) if total else 0
    return None


def rate_to_kilobytes(value: Any) -> float | None:
    """Connection rate from B/s to kB/s."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return round(value / 1000, 2)
