"""Stop rule of the fast refresh that follows a node after a command."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

STOP_TARGET = "target reached"
STOP_STABLE = "stable"
STOP_TIMEOUT = "max duration"


@dataclass
class FastRefreshTracker:
    """Decide when to stop polling a node quickly; first of these wins.

    * ``is_done()`` *and* unchanged since the last poll: some boxes echo the
      requested position before the motor moves;
    * ``stop_when_stable``: ``no_change_timeout`` s still *after a first change*
      (io-homecontrol motors may start late or report only at end of travel);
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
        """Start from the signature taken before the command."""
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
