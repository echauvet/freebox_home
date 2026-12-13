"""Stop rule of the fast refresh that follows a device after a command.

The router feeds the time and node snapshot after each poll and stops when
:meth:`FastRefreshTracker.update` returns a reason.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

STOP_TARGET = "target reached"
STOP_STABLE = "stable"
STOP_TIMEOUT = "max duration"


@dataclass
class FastRefreshTracker:
    """Decide when to stop polling a node quickly.

    Polling stops at the first of:

    * ``is_done()`` *and* the node unchanged since the previous poll: some
      boxes echo the requested position before the motor has moved;
    * with ``stop_when_stable``, no change for ``no_change_timeout`` seconds
      *after a first change*: io-homecontrol motors may start late or report
      only at the end of travel, so early stillness does not mean idle;
    * ``duration`` seconds after ``started``.
    """

    started: float
    duration: float
    initial_signature: tuple[Any, ...]
    stop_when_stable: bool = True
    no_change_timeout: float = 20
    is_done: Callable[[], bool] | None = None
    _last_signature: tuple[Any, ...] = field(init=False)
    _last_change: float | None = field(init=False, default=None)

    def __post_init__(self) -> None:
        """Start from the snapshot taken before the command."""
        self._last_signature = self.initial_signature

    @property
    def changed(self) -> bool:
        """True once the node changed since the command."""
        return self._last_change is not None

    @property
    def deadline(self) -> float:
        """Time after which polling stops in any case."""
        return self.started + self.duration

    def update(self, now: float, signature: tuple[Any, ...]) -> str | None:
        """Record a poll; return the stop reason, or None to keep polling."""
        unchanged = signature == self._last_signature
        if not unchanged:
            self._last_signature = signature
            self._last_change = now
        if unchanged and self.is_done is not None and self.is_done():
            return STOP_TARGET
        if (
            self.stop_when_stable
            and self._last_change is not None
            and now - self._last_change >= self.no_change_timeout
        ):
            return STOP_STABLE
        if now >= self.deadline:
            return STOP_TIMEOUT
        return None
