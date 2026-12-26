"""Detection of a hung io-homecontrol stack, and when the box may be rebooted.

After a day or two some boxes still answer the API while their io-homecontrol
radio (Somfy io, Velux...) moves nothing until reboot: commands get no reaction.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Consecutive unanswered commands that mean "hung": from two devices, or more of
# them from one (it may just be blocked, or a Velux refusing to open in the rain)
IO_FAILED_DEVICES = 2
IO_FAILURES_ONE_DEVICE = 3
# Only failures this recent count (seconds)
IO_FAILURE_WINDOW = 3600
# Minimum uptime (s) before an auto reboot, so a useless reboot cannot loop
MIN_UPTIME_FOR_AUTO_REBOOT = 6 * 3600


@dataclass
class IoHealth:
    """Outcome of the recent io-homecontrol commands."""

    # (time, device) of each failure
    _failures: list[tuple[float, int]] = field(default_factory=list)

    def record(self, now: float, device: int, reacted: bool) -> None:
        """Record whether ``device`` reacted to a command sent at about ``now``."""
        if reacted:
            self._failures.clear()
            return
        self._failures = [*self._recent(now), (now, device)]

    def _recent(self, now: float) -> list[tuple[float, int]]:
        return [f for f in self._failures if now - f[0] < IO_FAILURE_WINDOW]

    def hung(self, now: float) -> bool:
        """True when enough commands of the window got no reaction."""
        recent = self._recent(now)
        return (
            len({device for _, device in recent}) >= IO_FAILED_DEVICES
            or len(recent) >= IO_FAILURES_ONE_DEVICE
        )

    def reset(self) -> None:
        """Forget the failures (after a reboot of the box)."""
        self._failures.clear()


def may_auto_reboot(uptime: float | None) -> bool:
    """True when a box up for ``uptime`` seconds (None: unknown) may auto reboot."""
    return uptime is not None and uptime >= MIN_UPTIME_FOR_AUTO_REBOOT
