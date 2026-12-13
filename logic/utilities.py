"""Small pure helpers shared by the integration (no Home Assistant imports)."""

from __future__ import annotations

from datetime import date
import json
import re
from typing import Any


def node_device_identifier(mac: str, node_id: object) -> str:
    """Device registry identifier of a home node of the box ``mac``.

    Scoped to the box: two boxes, or a node and a disk, may share an id.
    """
    return f"{mac}-node_{node_id}"


def disk_device_identifier(mac: str, disk_id: object) -> str:
    """Device registry identifier of a disk of the box ``mac``."""
    return f"{mac}-disk_{disk_id}"


def player_device_identifier(mac: str, player_id: object) -> str:
    """Device registry identifier of a Freebox Player of the box ``mac``."""
    return f"{mac}-player_{player_id}"


def safe_get(dictionary: Any, *keys: str, default: Any = None) -> Any:
    """Walk nested dictionaries, returning ``default`` on any missing level.

    Example:
        safe_get({"a": {"b": 1}}, "a", "b")      # 1
        safe_get({"a": {}}, "a", "b", default=0)  # 0
    """
    current = dictionary
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
        if current is None:
            return default
    return current


def truncate_string(text: str, max_length: int = 100, suffix: str = "...") -> str:
    """Shorten ``text`` to ``max_length`` characters, ending with ``suffix``."""
    if len(text) <= max_length:
        return text
    return text[: max_length - len(suffix)] + suffix


def is_reboot_due(last_reboot: date | None, today: date, interval_days: int) -> bool:
    """Tell whether a scheduled reboot must run today.

    Days are compared as calendar dates so the result does not depend on the
    time Home Assistant was (re)started. ``last_reboot`` is ``None`` until the
    schedule has been initialised; the caller then records today as the start.
    """
    if interval_days <= 0 or last_reboot is None:
        return False
    return (today - last_reboot).days >= interval_days


# Prefix of ``model_info.name`` (e.g. "fbxgw9-r1/full") -> commercial name
FREEBOX_MODELS: dict[str, str] = {
    "fbxgw9": "Freebox Ultra",
    "fbxgw8": "Freebox Pop",
    "fbxgw7": "Freebox Delta",
    "fbxgw-r": "Freebox Revolution",
}


def freebox_model_name(model_id: str | None) -> str | None:
    """Commercial name of a Freebox server from its model id, None if unknown."""
    if not model_id:
        return None
    for prefix, name in FREEBOX_MODELS.items():
        if model_id.startswith(prefix):
            return name
    return None


# ------------------------------------------------------------- router data

# Values of ``state`` in the connection status (``GET /connection/``)
CONNECTION_STATES: tuple[str, ...] = ("going_up", "up", "going_down", "down")


def connection_state(value: Any) -> str | None:
    """Connection state, None when the box returns an undocumented value."""
    return value if value in CONNECTION_STATES else None


def lan_port_name(port: dict[str, Any]) -> str:
    """Display name of a LAN switch port: its name if any, else ``Port <id>``.

    The port name is not part of the documented API.
    """
    name = port.get("name")
    if isinstance(name, str) and name.strip():
        return name.strip()
    return f"Port {port.get('id')}"


def lan_port_speed(port: dict[str, Any] | None) -> int | None:
    """Negotiated speed of a LAN port in Mbit/s, None when no link.

    A port without link still reports a speed: it is meaningless then.
    """
    if not port or port.get("link") != "up":
        return None
    speed = port.get("speed")
    if speed is None:
        return None
    try:
        return int(speed)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- API errors

# freebox-api errors end with the JSON answer of the box:
# "Request failed (APIResponse: {...})"
_API_RESPONSE = re.compile(r"\(APIResponse: (\{.*\})\)$", re.DOTALL)

# Login error codes meaning the application token itself is refused (revoked
# in Freebox OS, box replaced or reset, or never validated): only a new
# authorisation helps. Other codes (rate limit, internal error...) are
# transient or unrelated to the token.
TOKEN_ERROR_CODES = frozenset({"invalid_token", "pending_token"})


def error_text(error: BaseException) -> str:
    """Message of an error, or its type when empty (timeouts have no message)."""
    return str(error) or type(error).__name__


def api_error_code(error: Exception) -> str | None:
    """``error_code`` of the box answer embedded in a freebox-api error."""
    match = _API_RESPONSE.search(str(error))
    if match is None:
        return None
    try:
        answer = json.loads(match.group(1))
    except ValueError:
        return None
    code = answer.get("error_code") if isinstance(answer, dict) else None
    return code if isinstance(code, str) else None


def is_token_refused(error: Exception) -> bool:
    """True when the box refuses the application token (see TOKEN_ERROR_CODES)."""
    return api_error_code(error) in TOKEN_ERROR_CODES
