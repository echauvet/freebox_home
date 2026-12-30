"""The Freebox OS client (``api/``) against a fake box served locally.

No real Freebox is needed: the fake box speaks the Freebox OS protocol
(challenge login, session header, error codes, event WebSocket), so these
tests hold for any model.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import hashlib
import hmac
import json
from pathlib import Path
import ssl
from typing import Any
from unittest.mock import patch

from aiohttp import ClientResponseError, ClientSession, WSServerHandshakeError, web
from aiohttp.test_utils import TestServer
from freebox_home.api import (
    AppTokenMissingError,
    AuthorizationError,
    FreeboxClient,
    HttpRequestError,
    InsufficientPermissionsError,
    InvalidTokenError,
    NotOpenError,
    client as client_module,
    create_ssl_context,
    endpoints,
)
import pytest

APP = {
    "app_id": "hass",
    "app_name": "Home Assistant",
    "app_version": "0.109",
    "device_name": "tests",
}
TOKEN = "app-token"
PERMISSIONS = {"settings": True, "home": True}


class FakeBox:
    """A Freebox answering on ``/api/v6/`` (state readable by the tests)."""

    def __init__(self) -> None:
        self.app_token = TOKEN
        self.challenge: str | None = "challenge-1"  # None: no result
        self.challenge_answer: dict[str, Any] | None = None  # raw result
        self.session = "session-1"
        self.logins = 0
        self.rotate = False  # a login makes the previous challenge invalid
        self.session_answer: dict[str, Any] | None = None  # raw result
        self.permissions = PERMISSIONS
        self.expire_next = False  # next request answers auth_required
        self.answers: dict[str, Any] = {}  # path -> raw answer (dict or text)
        self.authorize_status = ["pending", "granted"]
        self.authorize_answer: dict[str, Any] = {
            "success": True,
            "result": {"app_token": "new-token", "track_id": 7},
        }
        self.refuse_ws = 0  # WebSocket handshakes refused with 403
        self.requests: list[tuple[str, str, Any]] = []

    def app(self) -> web.Application:
        app = web.Application()
        app.router.add_get("/api/v6/login/", self.get_challenge)
        app.router.add_post("/api/v6/login/session/", self.post_session)
        app.router.add_post("/api/v6/login/authorize/", self.post_authorize)
        app.router.add_get("/api/v6/login/authorize/{track}", self.get_authorize)
        app.router.add_get("/api/v6/ws/event", self.ws_event)
        app.router.add_route("*", "/api/v6/{path:.*}", self.request)
        # Calls of a later API version: recorded with their absolute path
        app.router.add_route("*", "/{path:api/v(?:8|10)/.*}", self.request)
        return app

    async def get_challenge(self, _request: web.Request) -> web.Response:
        if self.challenge is None:
            return web.json_response({"success": True})
        return web.json_response(
            {
                "success": True,
                "result": self.challenge_answer or {"challenge": self.challenge},
            }
        )

    async def post_session(self, request: web.Request) -> web.Response:
        data = await request.json()
        expected = hmac.new(
            self.app_token.encode(), str(self.challenge).encode(), hashlib.sha1
        ).hexdigest()
        if data != {"app_id": "hass", "password": expected}:
            return web.json_response(
                {
                    "success": False,
                    "msg": "Invalid token",
                    "error_code": "invalid_token",
                }
            )
        self.logins += 1
        if self.rotate:
            self.challenge = f"challenge-{self.logins + 1}"
        if self.session_answer is not None:
            return web.json_response({"success": True, "result": self.session_answer})
        self.session = f"session-{self.logins}"
        return web.json_response(
            {
                "success": True,
                "result": {
                    "session_token": self.session,
                    "permissions": self.permissions,
                },
            }
        )

    async def post_authorize(self, request: web.Request) -> web.Response:
        self.requests.append(("POST", "login/authorize/", await request.json()))
        return web.json_response(self.authorize_answer)

    async def get_authorize(self, request: web.Request) -> web.Response:
        assert request.match_info["track"] == "7"
        status = self.authorize_status.pop(0)
        return web.json_response({"success": True, "result": {"status": status}})

    async def ws_event(self, request: web.Request) -> web.StreamResponse:
        if request.headers.get("X-Fbx-App-Auth") != self.session:
            raise web.HTTPForbidden
        if self.refuse_ws:
            self.refuse_ws -= 1
            raise web.HTTPForbidden
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_json({"action": "hello"})
        await ws.close()
        return ws

    async def request(self, request: web.Request) -> web.Response:
        path = request.match_info["path"]
        if path.startswith("api/"):
            path = f"/{path}"
        body: Any = None
        if request.content_type == "application/x-www-form-urlencoded":
            body = await request.text()
        elif request.can_read_body:
            body = await request.json()
        if request.headers.get("X-Fbx-App-Auth") != self.session or self.expire_next:
            self.expire_next = False
            return web.json_response(
                {"success": False, "error_code": "auth_required"}, status=403
            )
        self.requests.append((request.method, path, body))
        answer = self.answers.get(path, {"success": True, "result": {"done": path}})
        if isinstance(answer, str):  # an error page
            kind = "text/html" if answer.startswith("<") else "application/json"
            return web.Response(text=answer, content_type=kind, status=502)
        return web.json_response(answer)


@pytest.fixture
async def box() -> AsyncIterator[tuple[FakeBox, TestServer]]:
    fake = FakeBox()
    server = TestServer(fake.app())
    await server.start_server()
    try:
        yield fake, server
    finally:
        await server.close()


@pytest.fixture
async def session() -> AsyncIterator[ClientSession]:
    async with ClientSession() as http:
        yield http


@pytest.fixture(autouse=True)
def plain_http() -> Any:
    """The fake box serves HTTP; a real box only HTTPS."""
    with patch.object(client_module, "SCHEME", "http"):
        yield


def _token_file(tmp_path: Path, app_id: str = "hass", token: Any = TOKEN) -> Path:
    path = tmp_path / "token.conf"
    path.write_text(json.dumps({**APP, "app_id": app_id, "app_token": token}))
    return path


async def _open(
    box: tuple[FakeBox, TestServer],
    session: ClientSession,
    token_file: Path,
    **kwargs: Any,
) -> FreeboxClient:
    client = FreeboxClient(APP, token_file)
    _fake, server = box
    await client.open(session, server.host, server.port, **kwargs)
    return client


# ------------------------------------------------------------------ open


async def test_open_with_saved_token(box, session, tmp_path) -> None:
    """A saved token: nothing sent until the first request, which logs in."""
    fake, _server = box
    client = await _open(box, session, _token_file(tmp_path), request_token=False)
    assert client.is_open
    assert client.session is session
    assert fake.logins == 0
    assert client.access.app_token == TOKEN
    assert await client.system.get_config() == {"done": "system/"}
    assert fake.logins == 1
    assert await client.get_permissions() == PERMISSIONS
    assert fake.logins == 1  # same session


async def test_token_kept_across_app_versions(box, session, tmp_path) -> None:
    """The box binds the token to app_id: another version keeps it."""
    path = tmp_path / "token.conf"
    path.write_text(json.dumps({**APP, "app_version": "0.1", "app_token": TOKEN}))
    client = await _open(box, session, path, request_token=False)
    assert client.access.app_token == TOKEN


@pytest.mark.parametrize(
    "content",
    [
        None,  # missing
        "not json",
        "[]",
        json.dumps({"app_id": "hass"}),  # no token
        json.dumps({"app_id": "hass", "app_token": 3}),  # not a string
        json.dumps({"app_id": "other", "app_token": TOKEN}),  # another app
    ],
)
async def test_no_usable_token(box, session, tmp_path, content) -> None:
    """Never asks the box when not allowed to."""
    path = tmp_path / "token.conf"
    if content is not None:
        path.write_text(content)
    with pytest.raises(AppTokenMissingError):
        await _open(box, session, path, request_token=False)


async def test_unreadable_token_file(box, session, tmp_path) -> None:
    """A token path that cannot be read counts as missing."""
    with pytest.raises(AppTokenMissingError):
        await _open(box, session, tmp_path, request_token=False)  # a folder


async def test_invalid_descriptor(box, session, tmp_path) -> None:
    """An incomplete application descriptor is refused before any request."""
    client = FreeboxClient({"app_id": "hass"}, tmp_path / "token.conf")
    _fake, server = box
    with pytest.raises(InvalidTokenError):
        await client.open(session, server.host, server.port)


async def test_request_token_granted(box, session, tmp_path) -> None:
    """Asked on the box, accepted on the front panel, saved (same format as
    the freebox-api library, so tokens saved by older versions stay valid)."""
    fake, _server = box
    fake.app_token = "new-token"
    path = tmp_path / "token.conf"
    with patch.object(client_module, "AUTHORIZATION_POLL_INTERVAL", 0):
        client = await _open(box, session, path)
    assert fake.authorize_status == []  # pending, then granted
    assert fake.requests == [("POST", "login/authorize/", APP)]
    assert json.loads(path.read_text()) == {
        **APP,
        "app_token": "new-token",
        "track_id": 7,
    }
    assert await client.system.get_config() == {"done": "system/"}


@pytest.mark.parametrize("status", ["denied", "timeout", "unknown"])
async def test_request_token_refused(box, session, tmp_path, status) -> None:
    """A request refused on the box: error, nothing saved."""
    fake, _server = box
    fake.authorize_status = [status]
    path = tmp_path / "token.conf"
    with pytest.raises(AuthorizationError, match=status):
        await _open(box, session, path)
    assert not path.exists()


async def test_authorize_refused(box, session, tmp_path) -> None:
    """The box refuses the token request itself."""
    fake, _server = box
    fake.authorize_answer = {"success": False, "error_code": "ratelimited"}
    with pytest.raises(AuthorizationError) as err:
        await _open(box, session, tmp_path / "token.conf")
    assert err.value.error_code == "ratelimited"
    fake.authorize_answer = {"success": True, "result": {"track_id": 7}}
    with pytest.raises(AuthorizationError, match="without token"):
        await _open(box, session, tmp_path / "token.conf")


# -------------------------------------------------------------- requests


async def test_login_refused(box, session, tmp_path) -> None:
    """A revoked token: the error carries the box error code."""
    fake, _server = box
    fake.app_token = "revoked"
    client = await _open(box, session, _token_file(tmp_path))
    with pytest.raises(AuthorizationError) as err:
        await client.system.get_config()
    assert err.value.error_code == "invalid_token"
    assert str(err.value) == "Invalid token (invalid_token)"


async def test_expired_session_renewed(box, session, tmp_path) -> None:
    """auth_required: one new login, then the request is sent again."""
    fake, _server = box
    client = await _open(box, session, _token_file(tmp_path))
    await client.system.get_config()
    fake.expire_next = True
    assert await client.lan.get_hosts_list() == {"done": "lan/browser/pub"}
    assert fake.logins == 2


@pytest.mark.parametrize(
    ("code", "error"),
    [
        ("nodev", HttpRequestError),
        ("insufficient_rights", InsufficientPermissionsError),
        (None, HttpRequestError),
    ],
)
async def test_refusal(box, session, tmp_path, code, error) -> None:
    """A refusal raises with the box error code."""
    fake, _server = box
    fake.answers["switch/status/"] = {"success": False, "error_code": code}
    client = await _open(box, session, _token_file(tmp_path))
    with pytest.raises(error) as err:
        await client.switch.get_status()
    assert err.value.error_code == code


@pytest.mark.parametrize("answer", ["<html>restarting</html>", {"no": "success"}])
async def test_unusable_answer(box, session, tmp_path, answer) -> None:
    """An error page or a refusal without code."""
    fake, _server = box
    fake.answers["system/"] = answer
    client = await _open(box, session, _token_file(tmp_path))
    with pytest.raises((ClientResponseError, HttpRequestError)):
        await client.system.get_config()


async def test_malformed_json(box, session, tmp_path) -> None:
    """JSON cut short by a restart is no usable answer either."""
    fake, _server = box
    fake.answers["system/"] = '{"success": tr'
    client = await _open(box, session, _token_file(tmp_path))
    with pytest.raises(ClientResponseError, match="malformed JSON"):
        await client.system.get_config()


async def test_answer_not_an_object(box, session, tmp_path) -> None:
    """JSON that is not an object is no usable answer."""
    fake, _server = box
    fake.answers["system/"] = [1]
    client = await _open(box, session, _token_file(tmp_path))
    with pytest.raises(ClientResponseError, match="unexpected JSON"):
        await client.system.get_config()


async def test_login_without_result(box, session, tmp_path) -> None:
    """A login answer without result is a refused login."""
    fake, _server = box
    fake.challenge = None
    client = await _open(box, session, _token_file(tmp_path))
    with pytest.raises(AuthorizationError, match="Request refused"):
        await client.system.get_config()


@pytest.mark.parametrize("answer", [{}, {"session_token": None}])
async def test_login_without_token(box, session, tmp_path, answer) -> None:
    """Nor is there a session without its token."""
    fake, _server = box
    fake.session_answer = answer
    client = await _open(box, session, _token_file(tmp_path))
    with pytest.raises(AuthorizationError, match="without session token"):
        await client.system.get_config()


async def test_login_without_challenge(box, session, tmp_path) -> None:
    """A clear error, not a KeyError."""
    fake, _server = box
    fake.challenge_answer = {"logged_in": False}
    client = await _open(box, session, _token_file(tmp_path))
    with pytest.raises(AuthorizationError, match="without challenge"):
        await client.system.get_config()


async def test_concurrent_logins(box, session, tmp_path) -> None:
    """One login for requests and WebSocket sent together, first or renewed.

    Two at once left a session behind, or had the valid token refused when the
    challenge changed in between.
    """
    fake, _server = box
    fake.rotate = True
    client = await _open(box, session, _token_file(tmp_path))
    for logins in (1, 2):
        _config, _nodes, ws = await asyncio.gather(
            client.system.get_config(),
            client.home.get_home_nodes(),
            client.ws_connect(),
        )
        await ws.close()
        assert fake.logins == logins
        fake.session = "expired"  # the box forgets it: all are refused


# ------------------------------------------------- endpoints, one by one

# (call, HTTP verb, path, body sent)
ENDPOINTS: list[tuple[str, tuple[Any, ...], dict[str, Any], str, str, Any]] = [
    ("system.get_config", (), {}, "GET", "system/", None),
    ("system.reboot", (), {}, "POST", "system/reboot", None),
    ("connection.get_status", (), {}, "GET", "connection/", None),
    ("connection.get_xdsl", (), {}, "GET", "connection/xdsl/", None),
    ("connection.get_ftth", (), {}, "GET", "connection/ftth/", None),
    (
        "connection.get_aggregation",
        (),
        {},
        "GET",
        "/api/v10/connection/aggregation",
        None,
    ),
    (
        "connection.set_aggregation",
        ({"a": 1},),
        {},
        "PUT",
        "/api/v10/connection/aggregation",
        {"a": 1},
    ),
    ("lan.get_hosts_list", (), {}, "GET", "lan/browser/pub", None),
    ("lan.wake_lan_host", ({"mac": "m"},), {}, "POST", "lan/wol/pub/", {"mac": "m"}),
    ("call.get_calls_log", (), {}, "GET", "call/log/", None),
    (
        "call.mark_calls_log_as_read",
        (),
        {},
        "POST",
        "call/log/mark_all_as_read/",
        None,
    ),
    ("phone.start_dect_page", (), {}, "POST", "phone/dect_page_start/", None),
    ("phone.stop_dect_page", (), {}, "POST", "phone/dect_page_stop/", None),
    ("phone.start_fxs_ring", (), {}, "POST", "phone/fxs_ring_start/", None),
    ("phone.stop_fxs_ring", (), {}, "POST", "phone/fxs_ring_stop/", None),
    ("storage.get_disks", (), {}, "GET", "storage/disk/", None),
    ("storage.get_raids", (), {}, "GET", "storage/raid/", None),
    ("switch.get_status", (), {}, "GET", "switch/status/", None),
    ("switch.get_port_stats", (2,), {}, "GET", "switch/port/2/stats", None),
    ("wifi.get_global_config", (), {}, "GET", "wifi/config/", None),
    (
        "wifi.set_global_config",
        ({"enabled": True},),
        {},
        "PUT",
        "wifi/config/",
        {"enabled": True},
    ),
    ("wifi.get_bss", (), {}, "GET", "wifi/bss/", None),
    ("wifi.edit_wifi_bss", ("b1", {"a": 1}), {}, "PUT", "wifi/bss/b1", {"a": 1}),
    ("wifi.get_ap_list", (), {}, "GET", "wifi/ap/", None),
    ("wifi.get_wifi_planning", (), {}, "GET", "wifi/planning/", None),
    ("wifi.set_wifi_planning", ({"a": 1},), {}, "PUT", "wifi/planning/", {"a": 1}),
    (
        "wifi.start_wps_session",
        ({"bssid": "b"},),
        {},
        "POST",
        "wifi/wps/start/",
        {"bssid": "b"},
    ),
    ("home.get_home_nodes", (), {}, "GET", "home/nodes", None),
    ("home.get_home_node", (4,), {}, "GET", "home/nodes/4", None),
    (
        "home.get_home_endpoint_value",
        (4, 5),
        {},
        "GET",
        "home/endpoints/4/5",
        None,
    ),
    (
        "home.set_home_endpoint_value",
        (4, 5, {"value": 1}),
        {},
        "PUT",
        "home/endpoints/4/5",
        {"value": 1},
    ),
    ("player.get_players", (), {}, "GET", "player", None),
    ("player.get_player_status", (1,), {}, "GET", "player/1/api/v6/status/", None),
    (
        "player.get_player_volume",
        (1,),
        {},
        "GET",
        "player/1/api/v6/control/volume",
        None,
    ),
    (
        "player.update_player_volume",
        (),
        {"player_id": 1, "volume": 5},
        "PUT",
        "player/1/api/v6/control/volume",
        {"volume": 5},
    ),
    (
        "player.update_player_volume",
        (),
        {"player_id": 1, "mute": True},
        "PUT",
        "player/1/api/v6/control/volume",
        {"mute": True},
    ),
    (
        "player.execute_media_control_command",
        ("play_pause", 1),
        {},
        "POST",
        "player/1/api/v6/control/mediactrl",
        {"cmd": "play_pause"},
    ),
    (
        "player.open_media_url",
        ("tv:?c=2", 1),
        {},
        "POST",
        "player/1/api/v6/control/open",
        {"url": "tv:?c=2"},
    ),
    ("parental.get_profiles", (), {}, "GET", "/api/v8/profile", None),
    ("parental.get_network_controls", (), {}, "GET", "/api/v8/network_control", None),
    (
        "parental.edit_network_control",
        (3, {"a": 1}),
        {},
        "PUT",
        "/api/v8/network_control/3",
        {"a": 1},
    ),
    ("fw.get_all_port_forwarding_configuration", (), {}, "GET", "fw/redir/", None),
    (
        "fw.edit_port_forwarding_configuration",
        (3, {"a": 1}),
        {},
        "PUT",
        "fw/redir/3",
        {"a": 1},
    ),
    ("fw.get_dmz_configuration", (), {}, "GET", "fw/dmz/", None),
    ("fw.set_dmz_configuration", ({"a": 1},), {}, "PUT", "fw/dmz/", {"a": 1}),
    ("download.get_download_stats", (), {}, "GET", "downloads/stats/", None),
    (
        "download.set_download_throttling",
        ("slow",),
        {},
        "PUT",
        "downloads/throttling",
        {"throttling": "slow"},
    ),
    (
        "download.add_download_task_from_url",
        ("magnet:?x",),
        {},
        "POST",
        "downloads/add",
        "download_url=magnet%3A%3Fx",  # a form
    ),
    ("upnpigd.get_configuration", (), {}, "GET", "upnpigd/config/", None),
    (
        "upnpigd.set_configuration",
        ({"a": 1},),
        {},
        "PUT",
        "upnpigd/config/",
        {"a": 1},
    ),
    ("upnpav.get_configuration", (), {}, "GET", "upnpav/config/", None),
    ("upnpav.set_configuration", ({"a": 1},), {}, "PUT", "upnpav/config/", {"a": 1}),
    ("airmedia.get_configuration", (), {}, "GET", "airmedia/config/", None),
    (
        "airmedia.set_configuration",
        ({"a": 1},),
        {},
        "PUT",
        "airmedia/config/",
        {"a": 1},
    ),
    ("lcd.get_configuration", (), {}, "GET", "lcd/config", None),
    ("lcd.set_configuration", ({"a": 1},), {}, "PUT", "lcd/config", {"a": 1}),
    ("ftp.get_configuration", (), {}, "GET", "ftp/config/", None),
    ("ftp.set_configuration", ({"a": 1},), {}, "PUT", "ftp/config/", {"a": 1}),
    ("netshare.get_samba_configuration", (), {}, "GET", "netshare/samba/", None),
    (
        "netshare.set_samba_configuration",
        ({"a": 1},),
        {},
        "PUT",
        "netshare/samba/",
        {"a": 1},
    ),
    ("netshare.get_afp_configuration", (), {}, "GET", "netshare/afp/", None),
    (
        "netshare.set_afp_configuration",
        ({"a": 1},),
        {},
        "PUT",
        "netshare/afp/",
        {"a": 1},
    ),
]


@pytest.mark.parametrize(
    ("call", "args", "kwargs", "verb", "path", "body"),
    ENDPOINTS,
    ids=[f"{row[0]}-{i}" for i, row in enumerate(ENDPOINTS)],
)
async def test_endpoint(box, session, tmp_path, call, args, kwargs, verb, path, body):
    """Each call sends the documented verb, path and body."""
    fake, _server = box
    client = await _open(box, session, _token_file(tmp_path))
    group, method = call.split(".")
    result = await getattr(getattr(client, group), method)(*args, **kwargs)
    assert result == {"done": path}
    assert fake.requests == [(verb, path, body)]


def test_every_endpoint_tested() -> None:
    """No public call of the API groups escapes the table above."""
    calls = {row[0] for row in ENDPOINTS}
    for name, group in client_module.FreeboxClient.__annotations__.items():
        cls = getattr(endpoints, group.removeprefix("endpoints."))
        for method in dir(cls):
            if not method.startswith("_") and callable(getattr(cls, method)):
                assert f"{name}.{method}" in calls


# -------------------------------------------------- close, WebSocket, TLS


async def test_close(box, session, tmp_path) -> None:
    """Logout sent; the HTTP session stays open; closing twice is harmless."""
    fake, _server = box
    client = await _open(box, session, _token_file(tmp_path))
    await client.system.get_config()
    await client.close()
    assert fake.requests[-1] == ("POST", "login/logout", None)
    assert not client.is_open
    assert not session.closed
    await client.close()
    with pytest.raises(NotOpenError):
        await client.get_permissions()


async def test_close_without_login(box, session, tmp_path) -> None:
    """Never logged in: nothing to log out."""
    fake, _server = box
    client = await _open(box, session, _token_file(tmp_path))
    await client.close()
    assert fake.requests == []


async def test_close_box_gone(box, session, tmp_path) -> None:
    """A failing logout does not fail the close."""
    _fake, server = box
    client = await _open(box, session, _token_file(tmp_path))
    await client.system.get_config()
    await server.close()
    await client.close()
    assert not client.is_open


async def test_ws_connect(box, session, tmp_path) -> None:
    """Logs in first; a refused handshake is retried once after a new login."""
    fake, _server = box
    client = await _open(box, session, _token_file(tmp_path))
    async with await client.ws_connect(heartbeat=30) as ws:
        assert await ws.receive_json() == {"action": "hello"}
    assert fake.logins == 1

    fake.refuse_ws = 1
    async with await client.ws_connect() as ws:
        assert await ws.receive_json() == {"action": "hello"}
    assert fake.logins == 2

    fake.refuse_ws = 2
    with pytest.raises(WSServerHandshakeError):
        await client.ws_connect()
    assert fake.logins == 3


async def test_ws_connect_not_found(box, session, tmp_path) -> None:
    """Another handshake error is not retried."""
    fake, _server = box
    client = await _open(box, session, _token_file(tmp_path))
    with pytest.raises(WSServerHandshakeError) as err:
        await client.ws_connect("ws/none")
    assert err.value.status not in (401, 403)
    assert fake.logins == 1


async def test_get_permissions_logs_in(box, session, tmp_path) -> None:
    """Permissions come with the login."""
    client = await _open(box, session, _token_file(tmp_path))
    assert await client.get_permissions() == PERMISSIONS


async def test_refresh_permissions(box, session, tmp_path) -> None:
    """A refresh logs in again; without any change it leaves no session behind."""
    fake, _server = box
    fake.permissions = {"home": False}
    client = await _open(box, session, _token_file(tmp_path))
    assert await client.get_permissions(refresh=True) == {"home": False}
    assert client.access.session_token == "session-1"

    assert await client.get_permissions(refresh=True) == {"home": False}
    assert fake.requests == [("POST", "login/logout", None)]
    assert client.access.session_token == "session-1"

    fake.permissions = PERMISSIONS  # granted in Freebox OS meanwhile
    assert await client.get_permissions() == {"home": False}
    assert await client.get_permissions(refresh=True) == PERMISSIONS
    assert client.access.session_token == "session-3"
    assert len(fake.requests) == 1


def test_ssl_context() -> None:
    """Freebox CAs trusted, strict X.509 off, hostname still checked."""
    ctx = create_ssl_context()
    assert ctx.check_hostname
    assert not ctx.verify_flags & ssl.VERIFY_X509_STRICT
    assert len(ctx.get_ca_certs()) >= 3
