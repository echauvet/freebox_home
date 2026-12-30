"""Logged-in access to the Freebox OS API: session token, requests, WebSocket.

Login: the box sends a challenge; the password is HMAC-SHA1(app token,
challenge). The session token then goes in the ``X-Fbx-App-Auth`` header. An
expired session (``auth_required``, ``invalid_session``) is renewed once. The
challenge changes often: one login at a time, shared by the waiting requests.
"""

from __future__ import annotations

import asyncio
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
        self._login_lock = asyncio.Lock()

    @property
    def app_token(self) -> str:
        """Application token used to log in."""
        return self._app_token

    def url(self, path: str) -> str:
        """Absolute URL of an API path (``system/``)."""
        return urljoin(self.base_url, path)

    # ------------------------------------------------------------------ login

    async def login(self, expired: str | None = None) -> None:
        """Open a session, unless one other than ``expired`` is already open.

        The event WebSocket and the polls may both ask: the second one waits,
        then uses the session of the first.

        Raises:
            AuthorizationError: the box refuses the token (or the login).
        """
        async with self._login_lock:
            if self.session_token and self.session_token != expired:
                return
            self.session_token, self.permissions = await self._open_session()

    async def _open_session(self) -> tuple[str, dict[str, bool]]:
        """New ``(session token, permissions)``: answer the box challenge."""
        challenge = (await self._login_step("get", "login/", None)).get("challenge")
        if not isinstance(challenge, str):
            raise AuthorizationError("Login answer without challenge")
        password = hmac.new(
            self._app_token.encode(), challenge.encode(), hashlib.sha1
        ).hexdigest()
        result = await self._login_step(
            "post", "login/session/", {"app_id": self.app_id, "password": password}
        )
        token = result.get("session_token")
        if not isinstance(token, str) or not token:
            raise AuthorizationError("Login answer without session token")
        granted = result.get("permissions")
        permissions = dict(granted) if isinstance(granted, dict) else {}
        _LOGGER.debug("Freebox session opened, permissions: %s", permissions)
        return token, permissions

    async def refresh_permissions(self) -> None:
        """Read the permissions again: those of a session date from its login.

        A new login that grants nothing new is closed at once, and the session
        in use is kept: repeated checks leave no session behind on the box.
        """
        async with self._login_lock:
            token, permissions = await self._open_session()
            if self.session_token and permissions == self.permissions:
                await self._send("post", "login/logout", token)
            else:
                self.session_token, self.permissions = token, permissions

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
        token, self.session_token = self.session_token, None
        if token:
            await self._send("post", "login/logout", token)

    # --------------------------------------------------------------- requests

    async def request(
        self,
        verb: str,
        path: str,
        payload: Mapping[str, Any] | None = None,
        form: Mapping[str, str] | None = None,
    ) -> Any:
        """``result`` of an API request, logging in again once if needed.

        The body is ``payload`` as JSON, or ``form`` URL-encoded.

        Raises:
            InsufficientPermissionsError: the application lacks the permission.
            HttpRequestError: any other refusal (``error_code`` set).
            AuthorizationError: the login was refused.
            aiohttp.ClientError, TimeoutError: no usable answer.
        """
        await self.login()
        token = self.session_token
        answer = await self._send(verb, path, token, payload, form)
        if answer.get("error_code") in SESSION_EXPIRED:
            _LOGGER.debug("Freebox session expired, logging in again")
            await self.login(expired=token)
            answer = await self._send(verb, path, self.session_token, payload, form)
        if not answer.get("success"):
            message, code = _error(answer)
            if code == "insufficient_rights":
                raise InsufficientPermissionsError(message, code)
            raise HttpRequestError(message, code)
        return answer.get("result")

    async def _send(
        self,
        verb: str,
        path: str,
        token: str | None,
        payload: Mapping[str, Any] | None = None,
        form: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        response = await self.session.request(
            verb,
            self.url(path),
            json=payload,
            data=form,
            headers={AUTH_HEADER: token or ""},
            timeout=self._timeout,
        )
        return await read_answer(response)

    async def get(self, path: str) -> Any:
        """GET ``path``."""
        return await self.request("get", path)

    async def post(self, path: str, payload: Mapping[str, Any] | None = None) -> Any:
        """POST ``payload`` to ``path``."""
        return await self.request("post", path, payload)

    async def post_form(self, path: str, form: Mapping[str, str]) -> Any:
        """POST ``form`` to ``path``, URL-encoded instead of JSON."""
        return await self.request("post", path, form=form)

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
        await self.login()
        token = self.session_token
        try:
            return await self._ws_connect(path, token, **kwargs)
        except WSServerHandshakeError as err:
            if err.status not in WS_SESSION_REFUSED:
                raise
        _LOGGER.debug("Freebox WebSocket refused, logging in again")
        await self.login(expired=token)
        return await self._ws_connect(path, self.session_token, **kwargs)

    async def _ws_connect(
        self, path: str, token: str | None, **kwargs: Any
    ) -> ClientWebSocketResponse:
        ws: ClientWebSocketResponse = await self.session.ws_connect(
            self.ws_url(path),
            headers={AUTH_HEADER: token or ""},
            **kwargs,
        )
        return ws
