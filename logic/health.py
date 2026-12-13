"""Detection of a hung io-homecontrol stack, and when the box may be rebooted.

After a day or two some boxes still answer the API while their io-homecontrol
radio (Somfy io, Velux...) moves nothing until the box reboots. Seen from
here: commands followed by the fast refresh that get no reaction.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Consecutive unanswered commands that mean "hung" (one may be a blocked shutter)
IO_FAILURES_THRESHOLD = 2
# Only failures this recent count (seconds)
IO_FAILURE_WINDOW = 3600
# Minimum uptime (s) before an auto reboot, so a useless reboot cannot loop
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
    """True when a box up for ``uptime`` seconds (None: unknown) may auto reboot."""
    return uptime is not None and uptime >= MIN_UPTIME_FOR_AUTO_REBOOT
