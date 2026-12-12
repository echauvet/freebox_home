"""Detection of a hung io-homecontrol stack, and when the box may be rebooted.

After a day or two, some boxes keep answering the API while their
io-homecontrol radio (Somfy io shutters, Velux...) no longer moves anything:
only a reboot of the box brings it back. The symptom seen from here is a
command that gets no reaction: the device was told to move, was followed by
the fast refresh, and never changed.

Pure logic (no Home Assistant, no clock): the router feeds it the time and
the outcome of each command, so every rule is unit tested.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Commands without reaction, with no successful one in between, that make
# the io-homecontrol stack look hung. One alone may be a blocked shutter.
IO_FAILURES_THRESHOLD = 2
# Only failures this recent count (seconds)
IO_FAILURE_WINDOW = 3600
# The box is never rebooted automatically when it has been up for less than
# this (seconds): a reboot that does not help must not turn into a loop.
MIN_UPTIME_FOR_AUTO_REBOOT = 6 * 3600


@dataclass
class IoHealth:
    """Outcome of the recent io-homecontrol commands."""

    _failures: list[float] = field(default_factory=list)

    def record(self, now: float, reacted: bool) -> None:
        """Record whether a device reacted to a command sent at about ``now``."""
        if reacted:
            self._failures.clear()
            return
        self._failures = [t for t in self._failures if now - t < IO_FAILURE_WINDOW]
        self._failures.append(now)

    def hung(self, now: float) -> bool:
        """True when recent commands all got no reaction."""
        recent = [t for t in self._failures if now - t < IO_FAILURE_WINDOW]
        return len(recent) >= IO_FAILURES_THRESHOLD

    def reset(self) -> None:
        """Forget the failures (after a reboot of the box)."""
        self._failures.clear()


def may_auto_reboot(uptime: float | None) -> bool:
    """True when a box up for ``uptime`` seconds may be rebooted automatically.

    An unknown uptime does not allow it.
    """
    return uptime is not None and uptime >= MIN_UPTIME_FOR_AUTO_REBOOT
