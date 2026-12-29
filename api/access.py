"""Logged-in access to the Freebox OS API: session token, requests, WebSocket.

Login: the box sends a challenge; the password is HMAC-SHA1(app token,
challenge). The session token then goes in the ``X-Fbx-App-Auth`` header. An
expired session (``auth_required``, ``invalid_session``) is renewed once.
"""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
import hmac
import logging
from typing import Any
from urllib.parse import urljoin

from aiohttp import (
    ClientResponse,
    ClientResponseError,
    ClientSession,
    ClientTimeout,
    ClientWebSocketResponse,
    WSServerHandshakeError,
)

from .errors import AuthorizationError, HttpRequestError, InsufficientPermissionsError

_LOGGER = logging.getLogger(__name__)

AUTH_HEADER = "X-Fbx-App-Auth"
JSON = "application/json"
# Error codes of an expired session: log in again and retry once
SESSION_EXPIRED = frozenset({"auth_required", "invalid_session"})
# WebSocket handshake refused because of the session
WS_SESSION_REFUSED = frozenset({401, 403})


async def read_answer(response: ClientResponse) -> dict[str, Any]:
    """JSON answer of the box (released either way).

    Raises:
        aiohttp.ClientResponseError: the answer is not JSON (box restarting).
    """
    async with response:
        if response.content_type != JSON:
            raise ClientResponseError(
                response.request_info,
                response.history,
                status=response.status,
                message=f"unexpected {response.content_type} answer",
            )
        try:
            answer = await response.json()
        except ValueError as err:  # truncated by a restart
            raise ClientResponseError(
                response.request_info,
                response.history,
                status=response.status,
                message="malformed JSON answer",
            ) from err
    if not isinstance(answer, dict):
        raise ClientResponseError(
            response.request_info,
            response.history,
            status=response.status,
            message="unexpected JSON answer",
        )
    return answer


def _error(answer: Mapping[str, Any]) -> tuple[str, str | None]:
    """Message and error code of a refusal."""
    code = answer.get("error_code")
    return str(answer.get("msg") or "Request refused"), (
        code if isinstance(code, str) else None
    )


class Access:
    """Requests on one logged-in session (``session`` belongs to the caller)."""

    def __init__(
        self,
        session: ClientSession,
        base_url: str,
        app_id: str,
        app_token: str,
        timeout: float,
    ) -> None:
        """``base_url``: ``https://host:port/api/v6/``."""
        self.session = session
        self.base_url = base_url
        self.app_id = app_id
        self._app_token = app_token
        self._timeout = ClientTimeout(total=timeout)
        self.session_token: str | None = None
        self.permissions: dict[str, bool] = {}

    @property
    def app_token(self) -> str:
        """Application token used to log in."""
        return self._app_token

    def url(self, path: str) -> str:
        """Absolute URL of an API path (``system/``)."""
        return urljoin(self.base_url, path)

    # ------------------------------------------------------------------ login

    async def login(self) -> None:
        """Open a session: answer the challenge with the application token.

        Raises:
            AuthorizationError: the box refuses the token (or the login).
        """
        challenge = await self._login_step("get", "login/", None)
        password = hmac.new(
            self._app_token.encode(), str(challenge["challenge"]).encode(), hashlib.sha1
        ).hexdigest()
        result = await self._login_step(
            "post", "login/session/", {"app_id": self.app_id, "password": password}
        )
        self.session_token = result.get("session_token")
        permissions = result.get("permissions")
        self.permissions = dict(permissions) if isinstance(permissions, dict) else {}
        _LOGGER.debug("Freebox session opened, permissions: %s", self.permissions)

    async def refresh_permissions(self) -> None:
        """Read the permissions again: those of a session date from its login.

        A new login that grants nothing new is closed at once, and the session
        in use is kept: repeated checks leave no session behind on the box.
        """
        token, before = self.session_token, self.permissions
        await self.login()
        if token and self.permissions == before:
            try:
                await self.logout()
            finally:
                self.session_token = token

    async def _login_step(
        self, verb: str, path: str, payload: Mapping[str, Any] | None
    ) -> dict[str, Any]:
        response = await self.session.request(
            verb, self.url(path), json=payload, timeout=self._timeout
        )
        answer = await read_answer(response)
        result = answer.get("result")
        if not answer.get("success") or not isinstance(result, dict):
            raise AuthorizationError(*_error(answer))
        return result

    async def logout(self) -> None:
        """Close the session on the box (the HTTP session stays open).

        An expired session is not renewed just to close it.
        """
        if self.session_token:
            try:
                await self._send("post", "login/logout", None)
            finally:
                self.session_token = None

    # --------------------------------------------------------------- requests

    async def request(
        self, verb: str, path: str, payload: Mapping[str, Any] | None = None
    ) -> Any:
        """``result`` of an API request, logging in again once if needed.

        Raises:
            InsufficientPermissionsError: the application lacks the permission.
            HttpRequestError: any other refusal (``error_code`` set).
            AuthorizationError: the login was refused.
            aiohttp.ClientError, TimeoutError: no usable answer.
        """
        if not self.session_token:
            await self.login()
        answer = await self._send(verb, path, payload)
        if answer.get("error_code") in SESSION_EXPIRED:
            _LOGGER.debug("Freebox session expired, logging in again")
            await self.login()
            answer = await self._send(verb, path, payload)
        if not answer.get("success"):
            message, code = _error(answer)
            if code == "insufficient_rights":
                raise InsufficientPermissionsError(message, code)
            raise HttpRequestError(message, code)
        return answer.get("result")

    async def _send(
        self, verb: str, path: str, payload: Mapping[str, Any] | None
    ) -> dict[str, Any]:
        response = await self.session.request(
            verb,
            self.url(path),
            json=payload,
            headers={AUTH_HEADER: self.session_token or ""},
            timeout=self._timeout,
        )
        return await read_answer(response)

    async def get(self, path: str) -> Any:
        """GET ``path``."""
        return await self.request("get", path)

    async def post(self, path: str, payload: Mapping[str, Any] | None = None) -> Any:
        """POST ``payload`` to ``path``."""
        return await self.request("post", path, payload)

    async def put(self, path: str, payload: Mapping[str, Any]) -> Any:
        """PUT ``payload`` to ``path``."""
        return await self.request("put", path, payload)

    # -------------------------------------------------------------- WebSocket

    def ws_url(self, path: str) -> str:
        """``wss://`` URL of an API path (``ws/event``)."""
        return "ws" + self.url(path).removeprefix("http")

    async def ws_connect(self, path: str, **kwargs: Any) -> ClientWebSocketResponse:
        """Open an authenticated WebSocket, logging in again once if refused.

        ``kwargs`` go to ``aiohttp.ClientSession.ws_connect`` (``heartbeat``...).
        """
        if not self.session_token:
            await self.login()
        try:
            return await self._ws_connect(path, **kwargs)
        except WSServerHandshakeError as err:
            if err.status not in WS_SESSION_REFUSED:
                raise
        _LOGGER.debug("Freebox WebSocket refused, logging in again")
        await self.login()
        return await self._ws_connect(path, **kwargs)

    async def _ws_connect(self, path: str, **kwargs: Any) -> ClientWebSocketResponse:
        ws: ClientWebSocketResponse = await self.session.ws_connect(
            self.ws_url(path),
            headers={AUTH_HEADER: self.session_token or ""},
            **kwargs,
        )
        return ws
