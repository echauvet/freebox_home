"""Spacing of the HTTP requests sent to the box.

Requests already go one at a time; a minimum gap between them also spreads
the bursts (startup, return of the box after a reboot) over a few seconds.
"""

from __future__ import annotations

# Minimum time (s) between the end of a request and the start of the next one
MIN_REQUEST_GAP = 0.25
# Seconds an idle HTTPS connection is kept: the box closes them after about
# 60 s; reusing one spares the box a TLS handshake (default: 15 s).
KEEPALIVE_TIMEOUT = 50


class RequestPacer:
    """Tell how long to wait before the next request."""

    def __init__(self, gap: float = MIN_REQUEST_GAP) -> None:
        """Start with no previous request."""
        self._gap = gap
        self._last_end: float | None = None

    def delay(self, now: float) -> float:
        """Seconds to wait at ``now`` before sending a request."""
        if self._last_end is None:
            return 0.0
        return max(0.0, self._last_end + self._gap - now)

    def finished(self, now: float) -> None:
        """Record the end of a request (answered or failed) at ``now``."""
        self._last_end = now
