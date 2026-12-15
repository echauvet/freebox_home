"""WebSocket event listener, against a fake WebSocket."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Self
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from custom_components.freebox_home.box import events as events_module
from custom_components.freebox_home.box.events import FreeboxEventListener
from custom_components.freebox_home.logic.polling import (
    HOME_EVENT_CANDIDATES,
    HOME_VALUE_EVENT,
    LAN_HOST_EVENTS,
    Backoff,
)
from freebox_api.exceptions import AuthorizationError
import pytest

TEXT = aiohttp.WSMsgType.TEXT


def text(data: Any) -> aiohttp.WSMessage:
    """A text message; ``data`` is JSON encoded unless already a string."""
    payload = data if isinstance(data, str) else json.dumps(data)
    return aiohttp.WSMessage(TEXT, payload, None)


CLOSE = aiohttp.WSMessage(aiohttp.WSMsgType.CLOSE, None, None)
ACCEPTED = text({"action": "register", "success": True})
REFUSED = text({"action": "register", "success": False, "msg": "unknown event"})
LAN_EVENT = text(
    {
        "action": "notification",
        "source": "lan_host",
        "event": "lan_host_l3addr_reachable",
        "result": {"l2ident": {"id": "11:22:33:44:55:66"}},
    }
)
HOME_EVENT = text(
    {
        "action": "notification",
        "source": "home",
        "event": HOME_VALUE_EVENT,
        "result": {"node_id": 4, "value": True},
    }
)


class FakeWebSocket:
    """Plays ``messages`` back, then closes (or blocks when ``hang``)."""

    def __init__(self, messages: list[aiohttp.WSMessage], hang: bool = False) -> None:
        self._messages = list(messages)
        self._hang = hang
        self.sent: list[Any] = []
        self.closed = False
        self.close_code = 1000

    async def send_json(self, data: Any) -> None:
        self.sent.append(data)

    def __aiter__(self) -> FakeWebSocket:
        return self

    async def __anext__(self) -> aiohttp.WSMessage:
        if self._messages:
            return self._messages.pop(0)
        if self._hang:
            await asyncio.Event().wait()
        self.closed = True
        raise StopAsyncIteration

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object) -> None:
        self.closed = True

    def exception(self) -> BaseException | None:
        return None


def _listener(ws: Any = None, session_token: str | None = None):
    access = MagicMock(
        session_token=session_token,
        base_url="https://box.fbxos.fr:443/api/v6/",
        _refresh_session_token=AsyncMock(),
        _get_headers=MagicMock(return_value={"X-Fbx-App-Auth": "token"}),
    )
    access.session.ws_connect = AsyncMock(return_value=ws)
    on_lan, on_home, on_connection = MagicMock(), MagicMock(), MagicMock()
    listener = FreeboxEventListener(
        MagicMock(_access=access), on_lan, on_home, on_connection
    )
    return listener, access, on_lan, on_home, on_connection


async def test_listen_once() -> None:
    """Registration of each event, then dispatch until the connection closes."""
    ws = FakeWebSocket(
        [
            LAN_EVENT,  # before the answer: dispatched anyway
            ACCEPTED,  # LAN host events
            ACCEPTED,  # first home candidate
            CLOSE,  # second: no answer, not a refusal
            ACCEPTED,  # third
            HOME_EVENT,
            LAN_EVENT,
            text({"action": "notification", "source": "vm", "event": "vm_state"}),
            text("not json"),
            text({"action": "other"}),
            aiohttp.WSMessage(aiohttp.WSMsgType.BINARY, b"", None),
        ]
    )
    listener, access, on_lan, on_home, on_connection = _listener(ws)
    with patch.object(events_module, "STABLE_CONNECTION", 0):
        backoff = Backoff()
        backoff.next()
        backoff.next()
        assert await listener._listen_once(backoff) is False

    access._refresh_session_token.assert_awaited_once()
    assert access.session.ws_connect.await_args.args == (
        "wss://box.fbxos.fr:443/api/v6/ws/event",
    )
    assert ws.sent[0] == {"action": "register", "events": list(LAN_HOST_EVENTS)}
    assert ws.sent[1] == {"action": "register", "events": [HOME_EVENT_CANDIDATES[0]]}
    assert listener.accepted == {
        *LAN_HOST_EVENTS,
        HOME_EVENT_CANDIDATES[0],
        HOME_EVENT_CANDIDATES[2],
    }
    assert not listener.rejected
    assert listener.lan_pushed
    assert on_lan.call_count == 2
    on_home.assert_called_once_with(HOME_VALUE_EVENT, {"node_id": 4, "value": True})
    on_connection.assert_called_once_with(True)
    assert backoff.next() == 5  # reset after a stable connection


async def test_refusal_ends_the_connection() -> None:
    """The box closes after a refusal: stop there and ask to reconnect at once."""
    ws = FakeWebSocket([ACCEPTED, REFUSED, HOME_EVENT], hang=True)
    listener, _access, _lan, on_home, on_connection = _listener(
        ws, session_token="token"
    )
    assert await listener._listen_once(Backoff()) is True
    assert listener.rejected == {HOME_EVENT_CANDIDATES[0]}
    assert len(ws.sent) == 2  # nothing sent after the refusal
    assert ws.closed
    on_connection.assert_not_called()
    on_home.assert_not_called()


async def test_run_reconnects_at_once_after_a_refusal() -> None:
    """A refusal costs no reconnection delay; a dropped connection does."""
    listener, *_ = _listener(session_token="t")
    listen = AsyncMock(side_effect=[True, True, False, asyncio.CancelledError])
    sleep = AsyncMock()
    with (
        patch.object(listener, "_listen_once", listen),
        patch.object(events_module.asyncio, "sleep", sleep),
        pytest.raises(asyncio.CancelledError),
    ):
        await listener.run()
    assert listen.await_count == 4
    assert [call.args for call in sleep.await_args_list] == [(5,)]


async def test_refused_events_not_offered_again() -> None:
    """A refused candidate is skipped on the next connection."""
    ws = FakeWebSocket([ACCEPTED, ACCEPTED, ACCEPTED])
    listener, *_ = _listener(ws, session_token="token")
    listener.rejected.add(HOME_EVENT_CANDIDATES[1])
    await listener._listen_once(Backoff())
    assert {"action": "register", "events": [HOME_EVENT_CANDIDATES[1]]} not in ws.sent


async def test_registration_timeout() -> None:
    """A box that never answers a registration: not taken as a refusal."""
    ws = FakeWebSocket([], hang=True)
    listener, *_ = _listener(ws, session_token="token")
    with patch.object(events_module, "REGISTER_TIMEOUT", 0.01):
        assert await listener._register(ws, LAN_HOST_EVENTS) is None
    assert not listener.rejected


async def test_handshake_refused_renews_session() -> None:
    """An expired session: renewed for the next attempt."""
    listener, access, *_ = _listener(session_token="token")
    access.session.ws_connect.side_effect = aiohttp.WSServerHandshakeError(
        MagicMock(), (), status=403
    )
    with pytest.raises(aiohttp.WSServerHandshakeError):
        await listener._listen_once(Backoff())
    access._refresh_session_token.assert_awaited_once()

    access.session.ws_connect.side_effect = aiohttp.WSServerHandshakeError(
        MagicMock(), (), status=500
    )
    with pytest.raises(aiohttp.WSServerHandshakeError):
        await listener._listen_once(Backoff())
    access._refresh_session_token.assert_awaited_once()


@pytest.mark.parametrize(
    "error", [aiohttp.ClientError(), AuthorizationError("no"), RuntimeError("bug")]
)
async def test_run_reconnects(error: Exception) -> None:
    """Any error ends the connection; the listener waits and reconnects."""
    listener, access, _lan, _home, on_connection = _listener(session_token="t")
    listener.connected = True
    access.session.ws_connect.side_effect = error
    sleep = AsyncMock(side_effect=[None, asyncio.CancelledError])
    with (
        patch.object(events_module.asyncio, "sleep", sleep),
        pytest.raises(asyncio.CancelledError),
    ):
        await listener.run()
    assert access.session.ws_connect.await_count == 2
    assert sleep.await_args_list[0].args == (5,)
    on_connection.assert_called_once_with(False)
    assert not listener.connected


async def test_refusal_reported() -> None:
    """A refusal is reported, so the router can save it."""
    ws = FakeWebSocket([ACCEPTED, REFUSED], hang=True)
    listener, access, *_ = _listener(ws, session_token="token")
    on_rejected = MagicMock()
    listener = FreeboxEventListener(
        MagicMock(_access=access), MagicMock(), MagicMock(), MagicMock(), on_rejected
    )
    assert await listener._listen_once(Backoff()) is True
    on_rejected.assert_called_once_with()


async def test_lan_registration_without_answer_fails() -> None:
    """Box restarting: no answer to the LAN host events is a failed connection."""
    ws = FakeWebSocket([CLOSE], hang=True)
    listener, *_, on_connection = _listener(ws, session_token="token")
    with pytest.raises(ConnectionError):
        await listener._listen_once(Backoff())
    assert len(ws.sent) == 1  # no home candidate offered
    on_connection.assert_not_called()


async def test_closed_during_registration_fails() -> None:
    """Closed right after the LAN host answer: not reported as connected."""
    ws = FakeWebSocket([ACCEPTED])
    listener, *_, on_connection = _listener(ws, session_token="token")
    with pytest.raises(ConnectionError):
        await listener._listen_once(Backoff())
    on_connection.assert_not_called()


async def test_run_backs_off_after_a_failed_registration() -> None:
    """A failed registration waits for the backoff, like a dropped connection."""
    listener, *_ = _listener(session_token="t")
    listen = AsyncMock(
        side_effect=[ConnectionError("no answer"), asyncio.CancelledError]
    )
    sleep = AsyncMock()
    with (
        patch.object(listener, "_listen_once", listen),
        patch.object(events_module.asyncio, "sleep", sleep),
        pytest.raises(asyncio.CancelledError),
    ):
        await listener.run()
    assert [call.args for call in sleep.await_args_list] == [(5,)]
