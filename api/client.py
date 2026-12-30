"""``FreeboxClient``: application token, opening and closing, API groups.

The application token is asked once on the box front panel, then saved in a
JSON file. Its format is the one of the ``freebox-api`` library, which this
built-in client replaces: tokens saved by older versions stay valid. The box
binds it to ``app_id`` only: a new ``app_version`` or ``device_name`` keeps it.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
import json
import logging
from pathlib import Path
import ssl
from typing import Any

from aiohttp import ClientSession, ClientTimeout, ClientWebSocketResponse

from . import endpoints
from .access import Access, read_answer
from .errors import (
    AppTokenMissingError,
    AuthorizationError,
    InvalidTokenError,
    NotOpenError,
)

_LOGGER = logging.getLogger(__name__)

CERTIFICATES = Path(__file__).parent / "freebox_certificates.pem"
SCHEME = "https"  # the box only serves its API over TLS
APP_DESC_KEYS = ("app_id", "app_name", "app_version", "device_name")
DEFAULT_TIMEOUT = 10  # seconds per request
AUTHORIZATION_POLL_INTERVAL = 1  # seconds between authorization status checks
LOGOUT_TIMEOUT = 5  # seconds: the box may be the reason we close


def create_ssl_context() -> ssl.SSLContext:
    """Trust the system CAs plus the Freebox CAs (blocking: reads files).

    ``VERIFY_X509_STRICT`` (Python 3.13+ default) is cleared: the Freebox CA
    certificates fail it. Hostname verification stays on.
    """
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cafile=CERTIFICATES)
    ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return ctx


def read_token_file(token_file: Path) -> tuple[str | None, dict[str, Any]]:
    """Saved ``(app_token, app_desc)``; ``(None, {})`` when missing or corrupt.

    Blocking: run it in an executor.
    """
    try:
        data = json.loads(token_file.read_text())
        token = data["app_token"]
    except FileNotFoundError:
        return None, {}
    except (OSError, ValueError, KeyError, TypeError) as err:
        _LOGGER.warning("Unreadable application token file (%s): ignored", err)
        return None, {}
    if not isinstance(token, str):
        return None, {}
    return token, {key: data[key] for key in APP_DESC_KEYS if key in data}


def write_token_file(
    token_file: Path, app_token: str, track_id: int, app_desc: Mapping[str, str]
) -> None:
    """Save a granted token (blocking: run it in an executor)."""
    token_file.write_text(
        json.dumps({**app_desc, "app_token": app_token, "track_id": track_id})
    )


class FreeboxClient:
    """Freebox OS API client; ``open()`` it before use, ``close()`` it after.

    The HTTP session belongs to the caller: it sets TLS (``create_ssl_context``),
    keep-alive and request pacing, and closes it.
    """

    def __init__(
        self,
        app_desc: Mapping[str, str],
        token_file: Path,
        api_version: str = "v6",
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        """``app_desc``: app_id, app_name, app_version, device_name."""
        self.app_desc = dict(app_desc)
        self.token_file = token_file
        self.api_version = api_version
        self.timeout = timeout
        self._access: Access | None = None
        # HTTP session given to open(): the caller closes it
        self.session: ClientSession | None = None

    # ------------------------------------------------------------- API groups
    # Set by open(); reading one before raises AttributeError.
    system: endpoints.System
    connection: endpoints.Connection
    lan: endpoints.Lan
    call: endpoints.Call
    phone: endpoints.Phone
    storage: endpoints.Storage
    switch: endpoints.Switch
    wifi: endpoints.Wifi
    home: endpoints.Home
    player: endpoints.Player
    parental: endpoints.Parental
    fw: endpoints.Fw
    download: endpoints.Download
    upnpigd: endpoints.Upnpigd
    upnpav: endpoints.Upnpav
    airmedia: endpoints.Airmedia
    lcd: endpoints.Lcd
    ftp: endpoints.Ftp
    netshare: endpoints.Netshare

    @property
    def access(self) -> Access:
        """Logged-in access (raises NotOpenError before ``open()``)."""
        if self._access is None:
            raise NotOpenError("Freebox client not open")
        return self._access

    @property
    def is_open(self) -> bool:
        """True between ``open()`` and ``close()``."""
        return self._access is not None

    # --------------------------------------------------------- open and close

    async def open(
        self,
        session: ClientSession,
        host: str,
        port: int,
        *,
        request_token: bool = True,
    ) -> None:
        """Use the saved token, or ask the box for one if ``request_token``.

        Nothing is sent to the box until the first request when a token is
        saved. A token request waits for someone at the box front panel.

        Raises:
            InvalidTokenError: the application descriptor is incomplete.
            AppTokenMissingError: no usable token and ``request_token`` is False.
            AuthorizationError: the request was denied or timed out on the box.
            aiohttp.ClientError, TimeoutError: the box could not be reached.
        """
        self.session = session
        if not all(self.app_desc.get(key) for key in APP_DESC_KEYS):
            raise InvalidTokenError("Invalid application descriptor")
        app_token, saved_desc = await asyncio.to_thread(
            read_token_file, self.token_file
        )
        base_url = f"{SCHEME}://{host}:{port}/api/{self.api_version}/"
        if app_token is None or saved_desc.get("app_id") != self.app_desc["app_id"]:
            if not request_token:
                raise AppTokenMissingError(f"No valid application token for {host}")
            app_token = await self._request_token(session, base_url)
        access = Access(
            session, base_url, self.app_desc["app_id"], app_token, self.timeout
        )
        self._access = access
        for name, group in (
            ("system", endpoints.System),
            ("connection", endpoints.Connection),
            ("lan", endpoints.Lan),
            ("call", endpoints.Call),
            ("phone", endpoints.Phone),
            ("storage", endpoints.Storage),
            ("switch", endpoints.Switch),
            ("wifi", endpoints.Wifi),
            ("home", endpoints.Home),
            ("player", endpoints.Player),
            ("parental", endpoints.Parental),
            ("fw", endpoints.Fw),
            ("download", endpoints.Download),
            ("upnpigd", endpoints.Upnpigd),
            ("upnpav", endpoints.Upnpav),
            ("airmedia", endpoints.Airmedia),
            ("lcd", endpoints.Lcd),
            ("ftp", endpoints.Ftp),
            ("netshare", endpoints.Netshare),
        ):
            setattr(self, name, group(access))
        _LOGGER.debug("Freebox API ready at %s", base_url)

    async def close(self) -> None:
        """Log out (bounded, errors ignored); the HTTP session stays open."""
        access, self._access = self._access, None
        if access is None:
            return
        try:
            async with asyncio.timeout(LOGOUT_TIMEOUT):
                await access.logout()
        except Exception as err:  # noqa: BLE001 - closing must not fail
            _LOGGER.debug("Freebox logout failed: %s", err)

    # --------------------------------------------------------------- session

    async def get_permissions(self, *, refresh: bool = False) -> dict[str, bool]:
        """Permissions of the application, as granted in Freebox OS.

        They date from the login of the session, unless ``refresh``.
        """
        access = self.access
        if refresh:
            await access.refresh_permissions()
        else:
            await access.login()  # nothing sent when already logged in
        return dict(access.permissions)

    async def ws_connect(
        self, path: str = "ws/event", **kwargs: Any
    ) -> ClientWebSocketResponse:
        """Authenticated WebSocket (event notifications by default)."""
        return await self.access.ws_connect(path, **kwargs)

    # ---------------------------------------------------------- authorization

    async def _request_token(self, session: ClientSession, base_url: str) -> str:
        """Ask the box for a token, wait for the front panel answer, save it.

        Raises:
            AuthorizationError: denied, timed out, or refused by the box.
        """
        _LOGGER.info("No valid application token found, requesting a new one")
        result = await self._login_call(
            session, "post", f"{base_url}login/authorize/", self.app_desc
        )
        app_token, track_id = result.get("app_token"), result.get("track_id")
        if not isinstance(app_token, str) or not isinstance(track_id, int):
            raise AuthorizationError("Authorization answer without token")
        asked_user = False
        while True:
            status = (
                await self._login_call(
                    session, "get", f"{base_url}login/authorize/{track_id}", None
                )
            ).get("status")
            if status == "granted":
                break
            if status != "pending":
                # "denied", "timeout", "unknown" or anything unexpected
                raise AuthorizationError(f"Authorization {status}")
            if not asked_user:
                asked_user = True
                _LOGGER.warning(
                    "Please confirm the authorization request on the Freebox "
                    "front panel"
                )
            await asyncio.sleep(AUTHORIZATION_POLL_INTERVAL)
        await asyncio.to_thread(
            write_token_file, self.token_file, app_token, track_id, self.app_desc
        )
        _LOGGER.info("Application token obtained from the Freebox and saved")
        return app_token

    async def _login_call(
        self,
        session: ClientSession,
        verb: str,
        url: str,
        payload: Mapping[str, Any] | None,
    ) -> dict[str, Any]:
        response = await session.request(
            verb, url, json=payload, timeout=ClientTimeout(total=self.timeout)
        )
        answer = await read_answer(response)
        result = answer.get("result")
        if not answer.get("success") or not isinstance(result, dict):
            code = answer.get("error_code")
            raise AuthorizationError(
                str(answer.get("msg") or "Authorization refused"),
                code if isinstance(code, str) else None,
            )
        return result
