"""Option keys, bounds, defaults and validation helpers.

Single source of truth for option bounds: the options flow builds its schema
from them and setup re-validates stored options with :func:`sanitize_options`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
import logging
import re
from typing import Any, TypeVar

from .polling import (
    CALLS_INTERVAL,
    DOWNLOADS_INTERVAL,
    HOME_INTERVAL_ALARM,
    HOSTS_INTERVAL,
    LAN_PORTS_INTERVAL,
    LINE_INTERVAL,
    PLAYERS_INTERVAL,
    SETTINGS_INTERVAL,
    STORAGE_INTERVAL,
    SYSTEM_INTERVAL,
    WIFI_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

_T = TypeVar("_T")

CONF_REBOOT_INTERVAL_DAYS = "reboot_interval_days"
CONF_REBOOT_TIME = "reboot_time"
CONF_AUTO_REBOOT = "auto_reboot"
CONF_TEMP_REFRESH_INTERVAL = "temp_refresh_interval"
CONF_TEMP_REFRESH_DURATION = "temp_refresh_duration"
CONF_ALARM_CODE = "alarm_code"
CONF_POLL_HOME_INTERVAL = "poll_home_interval"
CONF_POLL_HOSTS_INTERVAL = "poll_hosts_interval"
CONF_POLL_SYSTEM_INTERVAL = "poll_system_interval"
CONF_POLL_LAN_PORTS_INTERVAL = "poll_lan_ports_interval"
CONF_POLL_CALLS_INTERVAL = "poll_calls_interval"
CONF_POLL_WIFI_INTERVAL = "poll_wifi_interval"
CONF_POLL_STORAGE_INTERVAL = "poll_storage_interval"
CONF_POLL_SETTINGS_INTERVAL = "poll_settings_interval"
CONF_POLL_LINE_INTERVAL = "poll_line_interval"
CONF_POLL_DOWNLOADS_INTERVAL = "poll_downloads_interval"
CONF_POLL_PLAYERS_INTERVAL = "poll_players_interval"

# (min, max) inclusive bounds
REBOOT_INTERVAL_RANGE = (0, 30)
TEMP_REFRESH_INTERVAL_RANGE = (1, 5)
TEMP_REFRESH_DURATION_RANGE = (30, 120)
PORT_RANGE = (1, 65535)

# Scheduled reboots are opt-in: a reboot cuts internet, phone and the alarm link.
DEFAULT_REBOOT_INTERVAL_DAYS = 0
DEFAULT_REBOOT_TIME = "03:00"
# On by default: it only acts when shutters are already stuck, never just after boot.
DEFAULT_AUTO_REBOOT = True
DEFAULT_TEMP_REFRESH_INTERVAL = 3
DEFAULT_TEMP_REFRESH_DURATION = 60
DEFAULT_PORT = 443


@dataclass(frozen=True)
class PollingOption:
    """Polling interval option of one data group, in seconds."""

    default: int
    bounds: tuple[int, int]  # (min, max) inclusive


# Lower bounds protect the box: every poll is a request it must answer.
POLLING_OPTIONS: dict[str, PollingOption] = {
    # home nodes while alarm sensors are present (slower otherwise)
    CONF_POLL_HOME_INTERVAL: PollingOption(HOME_INTERVAL_ALARM, (2, 300)),
    # connected devices, while their presence is not pushed
    CONF_POLL_HOSTS_INTERVAL: PollingOption(HOSTS_INTERVAL, (10, 600)),
    # temperatures, fans, connection, reachability of the box
    CONF_POLL_SYSTEM_INTERVAL: PollingOption(SYSTEM_INTERVAL, (15, 600)),
    CONF_POLL_LAN_PORTS_INTERVAL: PollingOption(LAN_PORTS_INTERVAL, (15, 600)),
    CONF_POLL_CALLS_INTERVAL: PollingOption(CALLS_INTERVAL, (60, 3600)),
    CONF_POLL_WIFI_INTERVAL: PollingOption(WIFI_INTERVAL, (60, 3600)),
    CONF_POLL_STORAGE_INTERVAL: PollingOption(STORAGE_INTERVAL, (300, 86400)),
    CONF_POLL_SETTINGS_INTERVAL: PollingOption(SETTINGS_INTERVAL, (60, 86400)),
    CONF_POLL_LINE_INTERVAL: PollingOption(LINE_INTERVAL, (60, 3600)),
    CONF_POLL_DOWNLOADS_INTERVAL: PollingOption(DOWNLOADS_INTERVAL, (15, 3600)),
    CONF_POLL_PLAYERS_INTERVAL: PollingOption(PLAYERS_INTERVAL, (10, 600)),
}

# HH:MM, or HH:MM:SS as returned by the time selector (seconds ignored)
_TIME_RE = re.compile(r"^([01]?[0-9]|2[0-3]):([0-5][0-9])(?::[0-5][0-9])?$")
_HOST_RE = re.compile(r"^[a-zA-Z0-9_:.\-\[\]]+$")


def _validate_int_range(value: Any, bounds: tuple[int, int], label: str) -> int:
    """Convert ``value`` to int and check it lies within ``bounds``.

    Raises:
        ValueError: if the value is not an integer or is out of range.
    """
    low, high = bounds
    try:
        number = int(value)
    except (TypeError, ValueError) as err:
        raise ValueError(f"Invalid {label}: {value!r} is not an integer") from err
    if not low <= number <= high:
        raise ValueError(f"Invalid {label}: must be {low}-{high}, got {number}")
    return number


def validate_reboot_interval(value: Any) -> int:
    """Validate the scheduled reboot interval, in days (0 disables)."""
    return _validate_int_range(value, REBOOT_INTERVAL_RANGE, "reboot interval")


def validate_temp_refresh_interval(value: Any) -> int:
    """Validate the fast polling interval used after a command, in seconds."""
    return _validate_int_range(
        value, TEMP_REFRESH_INTERVAL_RANGE, "temp refresh interval"
    )


def validate_temp_refresh_duration(value: Any) -> int:
    """Validate how long fast polling lasts after a command, in seconds."""
    return _validate_int_range(
        value, TEMP_REFRESH_DURATION_RANGE, "fast polling duration"
    )


def validate_polling_interval(key: str, value: Any) -> int:
    """Validate the polling interval option ``key``, in seconds."""
    return _validate_int_range(value, POLLING_OPTIONS[key].bounds, key)


def validate_port(value: Any) -> int:
    """Validate a TCP port number."""
    return _validate_int_range(value, PORT_RANGE, "port number")


def parse_time(value: Any) -> tuple[int, int]:
    """Return ``(hour, minute)`` of a 24-hour ``HH:MM`` (or ``HH:MM:SS``) time.

    Raises:
        ValueError: if the value is not a string in that format.
    """
    if not isinstance(value, str):
        raise ValueError(  # noqa: TRY004 - callers handle one error type
            f"Reboot time must be a string, got {type(value).__name__}"
        )
    match = _TIME_RE.match(value.strip())
    if match is None:
        raise ValueError(
            f"Reboot time must be in HH:MM format (24-hour), got '{value}'"
        )
    return int(match.group(1)), int(match.group(2))


def validate_reboot_time(value: Any) -> str:
    """Validate a 24-hour time and return it as ``HH:MM``.

    Raises:
        ValueError: if the value is not a string in ``HH:MM`` format.
    """
    hour, minute = parse_time(value)
    return f"{hour:02d}:{minute:02d}"


def validate_host(value: Any) -> str:
    """Basic sanity check of a hostname or IP address; returns it stripped.

    Raises:
        ValueError: if the host is empty, too long or has unexpected characters.
    """
    if not isinstance(value, str):
        raise ValueError(  # noqa: TRY004 - callers handle one error type
            f"Host must be a string, got {type(value).__name__}"
        )
    host = value.strip()
    if not host:
        raise ValueError("Host cannot be empty")
    if len(host) > 255:
        raise ValueError(f"Host too long ({len(host)} > 255 chars)")
    if not _HOST_RE.match(host):
        raise ValueError(f"Host contains invalid characters: '{host}'")
    return host


@dataclass(frozen=True)
class FreeboxOptions:
    """Validated integration options."""

    reboot_interval_days: int = DEFAULT_REBOOT_INTERVAL_DAYS
    reboot_time: str = DEFAULT_REBOOT_TIME
    temp_refresh_interval: int = DEFAULT_TEMP_REFRESH_INTERVAL
    temp_refresh_duration: int = DEFAULT_TEMP_REFRESH_DURATION
    alarm_code: str | None = None
    poll_home_interval: int = HOME_INTERVAL_ALARM
    poll_hosts_interval: int = HOSTS_INTERVAL
    poll_system_interval: int = SYSTEM_INTERVAL
    poll_lan_ports_interval: int = LAN_PORTS_INTERVAL
    poll_calls_interval: int = CALLS_INTERVAL
    poll_wifi_interval: int = WIFI_INTERVAL
    poll_storage_interval: int = STORAGE_INTERVAL
    poll_settings_interval: int = SETTINGS_INTERVAL
    poll_line_interval: int = LINE_INTERVAL
    poll_downloads_interval: int = DOWNLOADS_INTERVAL
    poll_players_interval: int = PLAYERS_INTERVAL
    # Reboot the box when its io-homecontrol stack looks hung
    auto_reboot: bool = DEFAULT_AUTO_REBOOT

    @property
    def reboot_hour_minute(self) -> tuple[int, int]:
        """Scheduled reboot time as ``(hour, minute)``."""
        return parse_time(self.reboot_time)


def validate_bool(value: Any) -> bool:
    """Validate a boolean option.

    Raises:
        TypeError: if ``value`` is not a boolean.
    """
    if not isinstance(value, bool):
        raise TypeError(f"not a boolean: {value!r}")
    return value


def sanitize_options(options: Mapping[str, Any]) -> FreeboxOptions:
    """Validate stored options, replacing any invalid value by its default.

    Options written by older versions were never validated, so a bad value
    (for example a 0 s fast polling interval) must not reach the timers.
    """

    def _pick(key: str, validator: Callable[[Any], _T], default: _T) -> _T:
        """Validated stored value of ``key``, or ``default``."""
        if key not in options or options[key] is None:
            return default
        try:
            return validator(options[key])
        except (TypeError, ValueError) as err:
            _LOGGER.warning("Ignoring option %s (%s); using %s", key, err, default)
            return default

    def _polling(key: str) -> int:
        """Validated polling interval ``key``, or its default."""
        return _pick(
            key,
            lambda value: validate_polling_interval(key, value),
            POLLING_OPTIONS[key].default,
        )

    alarm_code = options.get(CONF_ALARM_CODE)
    if alarm_code is not None:
        alarm_code = str(alarm_code).strip() or None

    return FreeboxOptions(
        reboot_interval_days=_pick(
            CONF_REBOOT_INTERVAL_DAYS,
            validate_reboot_interval,
            DEFAULT_REBOOT_INTERVAL_DAYS,
        ),
        reboot_time=_pick(CONF_REBOOT_TIME, validate_reboot_time, DEFAULT_REBOOT_TIME),
        auto_reboot=_pick(CONF_AUTO_REBOOT, validate_bool, DEFAULT_AUTO_REBOOT),
        temp_refresh_interval=_pick(
            CONF_TEMP_REFRESH_INTERVAL,
            validate_temp_refresh_interval,
            DEFAULT_TEMP_REFRESH_INTERVAL,
        ),
        temp_refresh_duration=_pick(
            CONF_TEMP_REFRESH_DURATION,
            validate_temp_refresh_duration,
            DEFAULT_TEMP_REFRESH_DURATION,
        ),
        alarm_code=alarm_code,
        poll_home_interval=_polling(CONF_POLL_HOME_INTERVAL),
        poll_hosts_interval=_polling(CONF_POLL_HOSTS_INTERVAL),
        poll_system_interval=_polling(CONF_POLL_SYSTEM_INTERVAL),
        poll_lan_ports_interval=_polling(CONF_POLL_LAN_PORTS_INTERVAL),
        poll_calls_interval=_polling(CONF_POLL_CALLS_INTERVAL),
        poll_wifi_interval=_polling(CONF_POLL_WIFI_INTERVAL),
        poll_storage_interval=_polling(CONF_POLL_STORAGE_INTERVAL),
        poll_settings_interval=_polling(CONF_POLL_SETTINGS_INTERVAL),
        poll_line_interval=_polling(CONF_POLL_LINE_INTERVAL),
        poll_downloads_interval=_polling(CONF_POLL_DOWNLOADS_INTERVAL),
        poll_players_interval=_polling(CONF_POLL_PLAYERS_INTERVAL),
    )
