"""Option bounds, defaults and validation helpers.

This module is deliberately free of Home Assistant imports so it can be unit
tested on its own. It is the single source of truth for option bounds: the
options flow builds its schema from these values and the integration
re-validates stored options with :func:`sanitize_options` at setup.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
import logging
import re
from typing import Any, TypeVar

_LOGGER = logging.getLogger(__name__)

_T = TypeVar("_T")

CONF_REBOOT_INTERVAL_DAYS = "reboot_interval_days"
CONF_REBOOT_TIME = "reboot_time"
CONF_TEMP_REFRESH_INTERVAL = "temp_refresh_interval"
CONF_TEMP_REFRESH_DURATION = "temp_refresh_duration"
CONF_ALARM_CODE = "alarm_code"

# (min, max) inclusive bounds
REBOOT_INTERVAL_RANGE = (0, 30)
TEMP_REFRESH_INTERVAL_RANGE = (1, 5)
TEMP_REFRESH_DURATION_RANGE = (30, 120)
PORT_RANGE = (1, 65535)

# Scheduled reboots are opt-in: rebooting the box cuts internet, phone and the
# alarm link, so it must never happen unless the user asked for it.
DEFAULT_REBOOT_INTERVAL_DAYS = 0
DEFAULT_REBOOT_TIME = "03:00"
DEFAULT_TEMP_REFRESH_INTERVAL = 2
DEFAULT_TEMP_REFRESH_DURATION = 60
DEFAULT_PORT = 443

_TIME_RE = re.compile(r"^([01]?[0-9]|2[0-3]):([0-5][0-9])$")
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


def validate_port(value: Any) -> int:
    """Validate a TCP port number."""
    return _validate_int_range(value, PORT_RANGE, "port number")


def validate_reboot_time(value: Any) -> str:
    """Validate a 24-hour ``HH:MM`` time and return it stripped.

    Raises:
        ValueError: if the value is not a string in ``HH:MM`` format.
    """
    if not isinstance(value, str):
        raise ValueError(  # noqa: TRY004 - callers handle one error type
            f"Reboot time must be a string, got {type(value).__name__}"
        )
    text = value.strip()
    if not _TIME_RE.match(text):
        raise ValueError(f"Reboot time must be in HH:MM format (24-hour), got '{text}'")
    return text


def parse_time(value: str) -> tuple[int, int]:
    """Return ``(hour, minute)`` from a time already checked by validate_reboot_time."""
    match = _TIME_RE.match(validate_reboot_time(value))
    assert match is not None  # guaranteed by validate_reboot_time
    return int(match.group(1)), int(match.group(2))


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

    @property
    def reboot_hour_minute(self) -> tuple[int, int]:
        """Scheduled reboot time as ``(hour, minute)``."""
        return parse_time(self.reboot_time)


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
        except ValueError as err:
            _LOGGER.warning("Ignoring option %s (%s); using %s", key, err, default)
            return default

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
    )
