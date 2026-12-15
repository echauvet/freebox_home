"""HTTP session to the box: TLS, one kept-alive connection, paced requests.

The SSL context and the token file are read in the executor, never in the
event loop.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from aiohttp import (
    ClientSession,
    TCPConnector,
    TraceConfig,
    TraceRequestEndParams,
    TraceRequestExceptionParams,
    TraceRequestStartParams,
)
from custom_components.freebox_home.api import FreeboxClient, create_ssl_context
from custom_components.freebox_home.logic.pacing import KEEPALIVE_TIMEOUT, RequestPacer

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)


def pacing_trace(pacer: RequestPacer) -> TraceConfig:
    """Hooks keeping ``pacer``'s gap between two HTTP requests to the box."""
    trace = TraceConfig()

    async def _before(
        _session: ClientSession, _ctx: Any, _params: TraceRequestStartParams
    ) -> None:
        if (delay := pacer.delay(time.monotonic())) > 0:
            await asyncio.sleep(delay)

    async def _after(
        _session: ClientSession,
        _ctx: Any,
        _params: TraceRequestEndParams | TraceRequestExceptionParams,
    ) -> None:
        pacer.finished(time.monotonic())

    trace.on_request_start.append(_before)
    trace.on_request_end.append(_after)
    trace.on_request_exception.append(_after)
    return trace


async def async_open_freebox(
    hass: HomeAssistant,
    api: FreeboxClient,
    host: str,
    port: int,
    *,
    request_token: bool = True,
) -> None:
    """Open ``api`` on a new paced HTTP session; on error the session is closed.

    ``request_token`` (user present only) asks the box panel for a missing token.

    Raises:
        InvalidTokenError: the application descriptor is invalid.
        AppTokenMissingError: no usable token and ``request_token`` is False.
        AuthorizationError: the request was denied or timed out on the box.
        aiohttp.ClientError, TimeoutError: the box could not be reached.
    """
    ssl_ctx = await hass.async_add_executor_job(create_ssl_context)
    # One kept-alive connection, requests spaced: see logic/pacing.py
    session = ClientSession(
        connector=TCPConnector(ssl=ssl_ctx, keepalive_timeout=KEEPALIVE_TIMEOUT),
        trace_configs=[pacing_trace(RequestPacer())],
    )
    _LOGGER.debug("Connecting to Freebox at %s:%s", host, port)
    try:
        await api.open(session, host, port, request_token=request_token)
    except BaseException:
        await session.close()
        raise
