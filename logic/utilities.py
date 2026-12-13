"""Small pure helpers shared by the integration (no Home Assistant imports)."""

from __future__ import annotations

from datetime import date
import json
import re
from typing import Any


def node_device_identifier(mac: str, node_id: object) -> str:
    """Device identifier of a home node, scoped to the box (ids are not unique)."""
    return f"{mac}-node_{node_id}"


def disk_device_identifier(mac: str, disk_id: object) -> str:
    """Device registry identifier of a disk of the box ``mac``."""
    return f"{mac}-disk_{disk_id}"


def player_device_identifier(mac: str, player_id: object) -> str:
    """Device registry identifier of a Freebox Player of the box ``mac``."""
    return f"{mac}-player_{player_id}"


def safe_get(dictionary: Any, *keys: str, default: Any = None) -> Any:
    """Walk nested dictionaries, returning ``default`` on any missing level."""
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
    """Tell whether a scheduled reboot is due today (calendar days, not restarts).

    False while ``last_reboot`` is None (schedule not initialised yet).
    """
    if interval_days <= 0 or last_reboot is None:
        return False
    return (today - last_reboot).days >= interval_days


# Prefix of ``model_info.name`` (e.g. "fbxgw9-r1/full") -> commercial name;
# the Mini 4K and the One share the Revolution prefix, told apart by suffix
FREEBOX_MODELS: dict[str, str] = {
    "fbxgw9": "Freebox Ultra",
    "fbxgw8": "Freebox Pop",
    "fbxgw7": "Freebox Delta",
    "fbxgw-r": "Freebox Revolution",
}
FREEBOX_R_VARIANTS: dict[str, str] = {
    "/mini": "Freebox Mini 4K",
    "/one": "Freebox One",
}


def freebox_model_name(model_id: str | None) -> str | None:
    """Commercial name of a Freebox server from its model id, None if unknown."""
    if not model_id:
        return None
    for prefix, name in FREEBOX_MODELS.items():
        if model_id.startswith(prefix):
            if prefix == "fbxgw-r":
                for suffix, variant in FREEBOX_R_VARIANTS.items():
                    if model_id.endswith(suffix):
                        return variant
            return name
    return None


# ------------------------------------------------------------- router data

# Values of ``state`` in the connection status (``GET /connection/``)
CONNECTION_STATES: tuple[str, ...] = ("going_up", "up", "going_down", "down")


def connection_state(value: Any) -> str | None:
    """Connection state, None when the box returns an undocumented value."""
    return value if value in CONNECTION_STATES else None


def lan_port_name(port: dict[str, Any]) -> str:
    """Name of a LAN port (undocumented field), else ``Port <id>``."""
    name = port.get("name")
    if isinstance(name, str) and name.strip():
        return name.strip()
    return f"Port {port.get('id')}"


def lan_port_speed(port: dict[str, Any] | None) -> int | None:
    """Negotiated speed in Mbit/s; None without link (the speed is then stale)."""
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

# Login error codes refusing the token itself (revoked, box reset, never
# validated): only a new authorisation helps. Other codes are transient.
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
