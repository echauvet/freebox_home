"""The HTTP session to the box: TLS, keep-alive, pacing; closed on failure."""

from __future__ import annotations

import time
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.freebox_home.api import AuthorizationError
from custom_components.freebox_home.box.session import async_open_freebox, pacing_trace
from custom_components.freebox_home.logic.pacing import KEEPALIVE_TIMEOUT, RequestPacer
import pytest

from homeassistant.core import HomeAssistant


async def test_open_session(hass: HomeAssistant) -> None:
    """One kept-alive connection, paced requests, given to the client."""
    api = MagicMock(open=AsyncMock())
    await async_open_freebox(hass, api, "box.example", 443, request_token=False)
    session = api.open.await_args.args[0]
    try:
        assert api.open.await_args.args[1:] == ("box.example", 443)
        assert api.open.await_args.kwargs == {"request_token": False}
        assert session.connector._keepalive_timeout == KEEPALIVE_TIMEOUT
        assert len(session.trace_configs) == 1
    finally:
        await session.close()


async def test_open_failure_closes_session(hass: HomeAssistant) -> None:
    """A refused opening leaves no session behind."""
    api = MagicMock(open=AsyncMock(side_effect=AuthorizationError("denied")))
    with pytest.raises(AuthorizationError):
        await async_open_freebox(hass, api, "box.example", 443)
    assert api.open.await_args.args[0].closed


async def test_pacing_trace() -> None:
    """A request just after another waits for the gap; the end is recorded."""
    pacer = RequestPacer(gap=10)
    trace = pacing_trace(pacer)
    with patch(
        "custom_components.freebox_home.box.session.asyncio.sleep", AsyncMock()
    ) as sleep:
        for hook in trace.on_request_start:
            await hook(None, None, None)
        sleep.assert_not_awaited()  # first request
        for hook in trace.on_request_end:
            await hook(None, None, None)
        for hook in trace.on_request_start:
            await hook(None, None, None)
        sleep.assert_awaited_once()
        assert 9 < sleep.await_args.args[0] <= 10
        for hook in trace.on_request_exception:
            await hook(None, None, None)
    assert pacer.delay(time.monotonic() + 10) == 0  # gap over
