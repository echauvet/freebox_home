"""Pure helpers to read Freebox Home node data.

Everything that interprets the JSON returned by the Freebox lives here, free
of Home Assistant imports, so it is covered by the unit tests in ``tests/``.
Entities only call these functions.

A home node looks like::

    {
        "id": 287, "label": "Cuisine", "category": "shutter",
        "type": {"inherit": "node::ios", "endpoints": [...]},   # all endpoints
        "show_endpoints": [                                        # with values
            {"id": 1, "name": "position_set", "ep_type": "signal", "value": 0},
            {"id": 2, "name": "position_set", "ep_type": "slot", "value": 0},
            ...
        ],
        "props": {...},
    }

``slot`` endpoints are commands, ``signal`` endpoints report a value.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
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

# Keyfob buttons, indexed by (value - 1) of the "pushed" endpoint
# Keyfob buttons, in the order of their endpoint values (1 to 4). These are
# the states of the "last action" sensor, translated in translations/*.json.
KEYFOB_BUTTONS: tuple[str, ...] = ("alarm_1_on", "alarm_off", "alarm_2_on", "not_used")


def as_text(value: Any) -> str | None:
    """``value`` as a string, None when missing.

    The Freebox returns some versions and models as numbers, while the Home
    Assistant device registry only accepts strings.
    """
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


def node_signature(node: Node | None) -> tuple[Any, ...]:
    """Hashable snapshot of the endpoint values, used to detect changes.

    The last history entry is included: the keyfob "last action" is read
    from it, while its value alone may not change.
    """
    if not node:
        return ()
    return tuple(
        (ep.get("id"), repr(ep.get("value")), repr((ep.get("history") or [None])[-1]))
        for ep in node.get("show_endpoints") or []
    )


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
    """Return the key of the last keyfob button pressed (see KEYFOB_BUTTONS).

    The endpoint value itself is unreliable when polling: the latest entry of
    its history is used instead.
    """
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
    """Free space of a partition in percent.

    A disk that is a RAID member reports ``total_bytes == 0``: 0 % is returned
    instead of dividing by zero.
    """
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
