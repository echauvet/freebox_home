"""Small pure helpers shared by the integration (no Home Assistant imports)."""

from __future__ import annotations

from datetime import date
from typing import Any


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
