"""Freebox WebSocket event listener (``/api/vX/ws/event``).

The connection reuses the HTTPS session of ``freebox_api`` (same certificates)
and its session token. On each connection the listener registers:

* the documented LAN host events, in one message;
* each undocumented home automation candidate alone, so that a refusal is
  isolated and logged. A candidate explicitly refused is not offered again
  until a reload.

The box closes the connection as soon as it refuses a registration: the
listener then reconnects at once, without the refused event. Otherwise it
reconnects with an exponential delay. A failure never stops polling, which
remains the fallback for everything.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
import json
import logging
import time
from typing import Any

import aiohttp
from freebox_api import Freepybox
from freebox_api.exceptions import AuthorizationError, HttpRequestError

from .logic.polling import (
    HOME_EVENT_CANDIDATES,
    LAN_HOST_EVENTS,
    MSG_HOME,
    MSG_LAN_HOST,
    MSG_REGISTER,
    Backoff,
    classify_message,
    ws_event_url,
)

_LOGGER = logging.getLogger(__name__)

HEARTBEAT = 30  # seconds between pings: detects a dead connection
REGISTER_TIMEOUT = 10  # seconds to wait for the answer to a registration
# A connection must last this long before the reconnection delay is reset:
# a box that closes right after accepting must not be hammered every 5 s.
STABLE_CONNECTION = 60

EventHandler = Callable[[str, Any], None]
ConnectionHandler = Callable[[bool], None]


class FreeboxEventListener:
    """Keep a WebSocket open to the box and dispatch its notifications."""

    def __init__(
        self,
        api: Freepybox,
        on_lan_host: EventHandler,
        on_home: EventHandler,
        on_connection: ConnectionHandler,
    ) -> None:
        """Set the handlers.

        ``on_lan_host`` and ``on_home`` receive ``(event, result)``;
        ``on_connection`` receives True once registered, False on disconnection.
        """
        self._api = api
        self._on_lan_host = on_lan_host
        self._on_home = on_home
        self._on_connection = on_connection
        self.connected = False
        # Events accepted on the current connection
        self.accepted: set[str] = set()
        # Events explicitly refused by the box (kept until a reload)
        self.rejected: set[str] = set()
        self._seen: set[tuple[str, str]] = set()

    @property
    def lan_pushed(self) -> bool:
        """True while LAN host events are being pushed."""
        return self.connected and all(e in self.accepted for e in LAN_HOST_EVENTS)

    async def run(self) -> None:
        """Connect, listen and reconnect until cancelled."""
        backoff = Backoff()
        while True:
            try:
                if await self._listen_once(backoff):
                    continue  # an event was refused: reconnect without it
            except (
                aiohttp.ClientError,
                AuthorizationError,
                ConnectionError,
                HttpRequestError,
                TimeoutError,
            ) as err:
                # Box down or token refused: the system poll reports it.
                _LOGGER.debug("Freebox event WebSocket error: %s", err)
            except Exception:  # the listener must never die
                _LOGGER.exception("Unexpected error in the Freebox event WebSocket")
            finally:
                self._set_connected(False)
            delay = backoff.next()
            _LOGGER.debug("Freebox event WebSocket: reconnecting in %.0fs", delay)
            await asyncio.sleep(delay)

    def _set_connected(self, connected: bool) -> None:
        """Record the connection state and tell the router when it changes."""
        if connected == self.connected:
            return
        self.connected = connected
        if not connected:
            self.accepted.clear()
        self._on_connection(connected)

    async def _listen_once(self, backoff: Backoff) -> bool:
        """Open one connection, register, then dispatch until it closes.

        Returns True when the box refused a home candidate: it closes the
        connection then, so the caller reconnects at once without it.
        """
        access = self._api._access  # noqa: SLF001 - no public accessor upstream
        if not access.session_token:
            await access._refresh_session_token()  # noqa: SLF001
        try:
            ws = await access.session.ws_connect(
                ws_event_url(access.base_url),
                headers={  # the session token is set above
                    key: value
                    for key, value in access._get_headers().items()  # noqa: SLF001
                    if value is not None
                },
                heartbeat=HEARTBEAT,
            )
        except aiohttp.WSServerHandshakeError as err:
            if err.status in (401, 403):
                # Session expired: renew it for the next attempt.
                await access._refresh_session_token()  # noqa: SLF001
            raise

        async with ws:
            if not await self._register_all(ws):
                return True
            self._set_connected(True)
            started = time.monotonic()
            async for msg in ws:
                if msg.type is aiohttp.WSMsgType.TEXT:
                    self._dispatch(self._parse(msg.data))
            lasted = time.monotonic() - started
            if lasted >= STABLE_CONNECTION:
                backoff.reset()
            _LOGGER.info(
                "Freebox event WebSocket closed after %.0fs (code %s%s)",
                lasted,
                ws.close_code,
                f", {ws.exception()}" if ws.exception() else "",
            )
        return False

    async def _register_all(self, ws: aiohttp.ClientWebSocketResponse) -> bool:
        """Register the LAN host events, then probe each home candidate.

        Returns False as soon as a candidate is refused: the box closes the
        connection after a refusal, so nothing more can be sent on it.
        """
        self.accepted.clear()
        if await self._register(ws, LAN_HOST_EVENTS):
            self.accepted.update(LAN_HOST_EVENTS)
        for event in HOME_EVENT_CANDIDATES:
            if event in self.rejected or ws.closed:
                continue
            answer = await self._register(ws, (event,))
            if answer:
                self.accepted.add(event)
            elif answer is False:
                self.rejected.add(event)
                _LOGGER.debug("Reconnecting to the event WebSocket without %s", event)
                return False
        _LOGGER.info(
            "Freebox event WebSocket connected; pushed events: %s; refused: %s",
            ", ".join(sorted(self.accepted)) or "none",
            ", ".join(sorted(self.rejected)) or "none",
        )
        return True

    async def _register(
        self, ws: aiohttp.ClientWebSocketResponse, events: tuple[str, ...]
    ) -> bool | None:
        """Register ``events``.

        Returns True when accepted, False when refused, None without answer
        (timeout or connection closed): that is not a refusal.
        Notifications arriving before the answer are dispatched normally.
        """
        await ws.send_json({"action": "register", "events": list(events)})
        try:
            async with asyncio.timeout(REGISTER_TIMEOUT):
                async for msg in ws:
                    if msg.type is not aiohttp.WSMsgType.TEXT:
                        return None
                    message = self._parse(msg.data)
                    if classify_message(message) != MSG_REGISTER:
                        self._dispatch(message)
                        continue
                    if message.get("success"):
                        return True
                    _LOGGER.debug(
                        "Freebox refused event(s) %s: %s",
                        events,
                        message.get("msg") or message.get("error_code"),
                    )
                    return False
        except TimeoutError:
            _LOGGER.debug("No answer to the registration of %s", events)
        return None

    @staticmethod
    def _parse(data: str) -> Any:
        """Decoded JSON message, None when it is not JSON."""
        try:
            return json.loads(data)
        except ValueError:
            return None

    def _dispatch(self, message: Any) -> None:
        """Send a LAN host or home notification to its handler."""
        kind = classify_message(message)
        if kind not in (MSG_LAN_HOST, MSG_HOME):
            if kind is not None and kind != MSG_REGISTER:
                _LOGGER.debug("Freebox event ignored: %s", message)
            return
        assert isinstance(message, Mapping)
        source = str(message.get("source") or "")
        event = str(message.get("event") or "")
        result = message.get("result")
        if (source, event) not in self._seen:
            # First occurrence: log its shape once, to learn the payloads.
            self._seen.add((source, event))
            _LOGGER.info(
                "First Freebox event %s/%s, fields: %s",
                source,
                event,
                sorted(result)
                if isinstance(result, Mapping)
                else type(result).__name__,
            )
        _LOGGER.debug("Freebox event %s/%s: %s", source, event, result)
        handler = self._on_lan_host if kind == MSG_LAN_HOST else self._on_home
        handler(event, result)
