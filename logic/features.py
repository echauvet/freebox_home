"""Optional API groups, requested only while one of their entities is enabled.

Pure helpers reading their JSON (settings, Wi-Fi BSS, parental filters, port
forwards, line, downloads, players). Field names follow the Freebox OS API;
every reader tolerates a missing or malformed field (returns None).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .utilities import safe_get

# Watch keys: one per setting or list, "line", "downloads", "player:<id>"
SETTING_KEYS: tuple[str, ...] = (
    "wifi_planning",
    "dmz",
    "upnpigd",
    "samba",
    "afp",
    "ftp",
    "upnpav",
    "airmedia",
    "lcd",
    "lte",
)
LIST_KEYS: tuple[str, ...] = ("bss", "parental", "redirs")
LINE_KEY = "line"
DOWNLOADS_KEY = "downloads"
PLAYER_PREFIX = "player:"

# Polling groups (see router.FreeboxRouter.poll_intervals)
GROUP_SETTINGS = "settings"
GROUP_LINE = "line"
GROUP_DOWNLOADS = "downloads"
GROUP_PLAYERS = "players"
FEATURE_GROUPS: tuple[str, ...] = (
    GROUP_SETTINGS,
    GROUP_LINE,
    GROUP_DOWNLOADS,
    GROUP_PLAYERS,
)

# Documented values of downloads/stats "throttling_mode"
THROTTLING_MODES: tuple[str, ...] = ("normal", "slow", "hibernate", "schedule")
# Documented values of connection/xdsl "status.status"
XDSL_STATES: tuple[str, ...] = (
    "down",
    "training",
    "started",
    "chan_analysis",
    "msg_exchange",
    "showtime",
    "disabled",
)


def player_key(player_id: object) -> str:
    """Watch key of one Freebox Player."""
    return f"{PLAYER_PREFIX}{player_id}"


def feature_group(key: str) -> str | None:
    """Polling group of a watch key, None when unknown."""
    if key in SETTING_KEYS or key in LIST_KEYS:
        return GROUP_SETTINGS
    if key == LINE_KEY:
        return GROUP_LINE
    if key == DOWNLOADS_KEY:
        return GROUP_DOWNLOADS
    if key.startswith(PLAYER_PREFIX):
        return GROUP_PLAYERS
    return None


def _number(value: Any) -> float | None:
    return (
        None
        if isinstance(value, bool) or not isinstance(value, int | float)
        else float(value)
    )


def scaled(value: Any, divisor: float) -> float | None:
    """``value / divisor`` rounded to 2 decimals, None when not a number."""
    number = _number(value)
    return None if number is None else round(number / divisor, 2)


def _tenths(side: Mapping[str, Any], key: str) -> float | None:
    """XDSL value in dB: ``<key>_10`` (tenths) when given, else ``<key>``."""
    precise = scaled(side.get(f"{key}_10"), 10)
    return precise if precise is not None else scaled(side.get(key), 1)


def xdsl_values(data: Any) -> dict[str, Any]:
    """Line sensors of ``GET connection/xdsl``: status, attenuation, SNR, max rate."""
    if not isinstance(data, Mapping):
        return {}
    values: dict[str, Any] = {}
    status = safe_get(data, "status", "status")
    values["xdsl_status"] = status if status in XDSL_STATES else None
    for direction in ("down", "up"):
        side = data.get(direction)
        side = side if isinstance(side, Mapping) else {}
        values[f"xdsl_{direction}_attn"] = _tenths(side, "attn")
        values[f"xdsl_{direction}_snr"] = _tenths(side, "snr")
        values[f"xdsl_{direction}_maxrate"] = _number(side.get("maxrate"))  # kbit/s
    return values


def ftth_values(data: Any) -> dict[str, Any]:
    """Line sensors of ``GET connection/ftth``: SFP optical power (dBm), link."""
    if not isinstance(data, Mapping):
        return {}
    reports_power = data.get("sfp_has_power_report") is not False
    link = data.get("link")
    return {
        # Hundredths of dBm
        "ftth_rx_power": scaled(data.get("sfp_pwr_rx"), 100) if reports_power else None,
        "ftth_tx_power": scaled(data.get("sfp_pwr_tx"), 100) if reports_power else None,
        "ftth_link": link if isinstance(link, bool) else None,
    }


def setting_flag(settings: Mapping[str, Any] | None, field: str) -> bool | None:
    """Boolean ``field`` of a setting, None when absent (not on this model)."""
    value = (settings or {}).get(field)
    return value if isinstance(value, bool) else None


# ------------------------------------------------------------------- Wi-Fi


def bss_params(bss: Mapping[str, Any]) -> Mapping[str, Any]:
    """Effective parameters of a BSS (the shared ones when it uses them)."""
    key = "shared_bss_params" if bss.get("use_shared_params") else "bss_params"
    params = bss.get(key)
    return params if isinstance(params, Mapping) else {}


def bss_label(bss: Mapping[str, Any], ap_names: Mapping[Any, str]) -> str:
    """``SSID (band)`` of a BSS; SSIDs are often the same on every band."""
    ssid = str(bss_params(bss).get("ssid") or bss.get("id") or "Wi-Fi")
    band = ap_names.get(bss.get("phy_id"))
    return f"{ssid} ({band})" if band else ssid


def bss_enabled(bss: Mapping[str, Any] | None) -> bool | None:
    """Whether a BSS is enabled, None when unknown."""
    if not bss:
        return None
    enabled = (bss.get("bss_params") or {}).get("enabled")
    if isinstance(enabled, bool):
        return enabled
    state = safe_get(bss, "status", "state")
    return None if state is None else state == "active"


def bss_station_count(bss: Mapping[str, Any] | None) -> int | None:
    """Stations connected to a BSS."""
    count = safe_get(bss, "status", "sta_count")
    return count if isinstance(count, int) and not isinstance(count, bool) else None


# ------------------------------------------------------- parental, firewall


def parental_label(rule: Mapping[str, Any]) -> str:
    """Description of a parental filter."""
    return str(rule.get("desc") or "").strip() or f"Filter {rule.get('id')}"


def parental_allowed(rule: Mapping[str, Any] | None) -> bool | None:
    """Internet allowed by a parental filter right now (web only counts)."""
    mode = (rule or {}).get("current_mode")
    return None if not isinstance(mode, str) else mode != "denied"


def parental_payload(rule: Mapping[str, Any], allow: bool) -> dict[str, Any]:
    """Update allowing or denying access now.

    Allowing drops the forced mode when the planning allows access anyway,
    so the planning applies again; otherwise access is forced.
    """
    if not allow:
        return {"forced": True, "forced_mode": "denied"}
    if rule.get("scheduled_mode") in ("allowed", "webonly"):
        return {"forced": False}
    return {"forced": True, "forced_mode": "allowed"}


def redir_label(redir: Mapping[str, Any]) -> str:
    """Comment of a port forward, or ``TCP 8080`` (``TCP 8000-8010``)."""
    comment = str(redir.get("comment") or "").strip()
    if comment:
        return comment
    start, end = redir.get("wan_port_start"), redir.get("wan_port_end")
    ports = f"{start}-{end}" if end not in (None, start) else str(start)
    return f"{str(redir.get('ip_proto') or '').upper()} {ports}".strip()


# ----------------------------------------------------------------- players


def player_label(player: Mapping[str, Any]) -> str:
    """Name of a Freebox Player."""
    return str(player.get("device_name") or "").strip() or (
        f"Freebox Player {player.get('id')}"
    )


def player_power(status: Mapping[str, Any] | None) -> bool | None:
    """True when the player runs, False in standby, None when unknown."""
    power = (status or {}).get("power_state")
    if power == "running":
        return True
    if power == "standby":
        return False
    return None


def player_media_title(status: Mapping[str, Any] | None) -> str | None:
    """Channel shown by the TV application, if any."""
    name = safe_get(status, "foreground_app", "context", "channel", "channelName")
    return name if isinstance(name, str) and name else None


def volume_level(volume: Mapping[str, Any] | None) -> float | None:
    """Player volume, 0..1."""
    level = scaled((volume or {}).get("volume"), 100)
    return None if level is None else max(0.0, min(1.0, level))
