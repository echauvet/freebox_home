"""Non-blocking replacement for ``Freepybox.open()`` (HTTPS session and app token).

Upstream builds its SSL context and reads the token file in the event loop: here
they run in the executor; the rest mirrors upstream via private helpers.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import ssl
import time
from typing import Any, override

from aiohttp import (
    ClientResponse,
    ClientResponseError,
    ClientSession,
    TCPConnector,
    TraceConfig,
    TraceRequestEndParams,
    TraceRequestExceptionParams,
    TraceRequestStartParams,
)
from custom_components.freebox_home.logic.pacing import KEEPALIVE_TIMEOUT, RequestPacer
from freebox_api import aiofreepybox
from freebox_api.aiofreepybox import (
    Access,
    Airmedia,
    Call,
    Connection,
    Dhcp,
    Download,
    Freeplug,
    Freepybox,
    Fs,
    Ftp,
    Fw,
    Home,
    Lan,
    Lcd,
    Netshare,
    Notifications,
    Parental,
    Phone,
    Player,
    Remote,
    Rrd,
    Storage,
    Switch,
    System,
    Tv,
    Upnpav,
    Upnpigd,
    Wifi,
)
from freebox_api.exceptions import AuthorizationError, InvalidTokenError

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

CERTIFICATES = Path(aiofreepybox.__file__).parent / "freebox_certificates.pem"
AUTHORIZATION_POLL_INTERVAL = 1  # seconds between authorisation status checks


class AppTokenMissingError(AuthorizationError):
    """No usable application token, and requesting one was not allowed."""


class CheckedAccess(Access):
    """``Access`` failing on an answer that is not JSON.

    Upstream returns the raw response then (an error page while the box
    restarts): callers would get it instead of their data. It is released
    and turned into a connection error, so callers treat it as "no answer".
    """

    @override
    async def _perform_request(self, verb: Any, end_url: str, **kwargs: Any) -> Any:
        result = await super()._perform_request(  # type: ignore[no-untyped-call]
            verb, end_url, **kwargs
        )
        if isinstance(result, ClientResponse):
            result.release()
            raise ClientResponseError(
                result.request_info,
                result.history,
                status=result.status,
                message=f"unexpected {result.content_type} answer",
            )
        return result


def _build_ssl_context() -> ssl.SSLContext:
    """Trust the system CAs plus the Freebox CA bundle shipped with freebox_api.

    ``VERIFY_X509_STRICT`` (Python 3.13+ default) is cleared: the Freebox CA
    certificates fail it. Hostname verification stays on.
    """
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cafile=CERTIFICATES)
    ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return ctx


async def _async_request_token(
    hass: HomeAssistant, api: Freepybox, base_url: str
) -> str:
    """Request a new application token (accepted on the front panel) and save it.

    Raises:
        AuthorizationError: the request was denied, timed out or is unknown.
    """
    _LOGGER.info("No valid application token found, requesting a new one")
    app_token, track_id = await api._get_app_token(  # noqa: SLF001
        base_url, api.app_desc, api.timeout
    )
    asked_user = False
    while True:
        status = await api._get_authorization_status(  # noqa: SLF001
            base_url, track_id, api.timeout
        )
        if status == "granted":
            break
        if status != "pending":
            # "denied", "timeout", "unknown" or anything unexpected
            raise AuthorizationError(f"Authorization {status}")
        if not asked_user:
            asked_user = True
            _LOGGER.warning(
                "Please confirm the authorization request on the Freebox front panel"
            )
        await asyncio.sleep(AUTHORIZATION_POLL_INTERVAL)

    await hass.async_add_executor_job(
        api._writefile_app_token,  # noqa: SLF001
        app_token,
        track_id,
        api.app_desc,
        api.token_file,
    )
    _LOGGER.info("Application token obtained from the Freebox and saved")
    return app_token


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


def _attach_sub_apis(api: Freepybox, access: Access) -> None:
    """Create the same sub-APIs as ``Freepybox.open()``."""
    api.tv = Tv(access)
    api.system = System(access)
    api.dhcp = Dhcp(access)
    api.airmedia = Airmedia(access)
    api.player = Player(access)
    api.switch = Switch(access)
    api.lan = Lan(access)
    api.storage = Storage(access)
    api.lcd = Lcd(access)
    api.wifi = Wifi(access)
    api.phone = Phone(access)
    api.ftp = Ftp(access)
    api.fs = Fs(access)
    api.fw = Fw(access)
    api.freeplug = Freeplug(access)
    api.call = Call(access)
    api.connection = Connection(access)
    api.download = Download(access)
    api.home = Home(access)
    api.parental = Parental(access)
    api.netshare = Netshare(access)
    api.notifications = Notifications(access)
    api.remote = Remote(access)
    api.rrd = Rrd(access)
    api.upnpav = Upnpav(access)
    api.upnpigd = Upnpigd(access)


async def async_open_freebox(
    hass: HomeAssistant,
    api: Freepybox,
    host: str,
    port: int,
    *,
    request_token: bool = True,
) -> None:
    """Open ``api`` like ``Freepybox.open()``, without blocking the event loop.

    ``request_token`` (user present only) asks the box panel for a missing token.
    A saved token is bound to ``app_id`` only. On error the session is closed.

    Raises:
        InvalidTokenError: the application descriptor is invalid.
        AppTokenMissingError: no usable token and ``request_token`` is False.
        AuthorizationError: the request was denied or timed out on the box.
        HttpRequestError, aiohttp.ClientError: the box could not be reached.
    """
    if not api._is_app_desc_valid(api.app_desc):  # noqa: SLF001
        raise InvalidTokenError("Invalid application descriptor")

    ssl_ctx = await hass.async_add_executor_job(_build_ssl_context)
    file_data: tuple[str | None, int | None, dict[str, Any] | None]
    try:
        file_data = await hass.async_add_executor_job(
            api._readfile_app_token,  # noqa: SLF001
            api.token_file,
        )
    except (OSError, ValueError, KeyError) as err:
        # Truncated or corrupt file: handled like a missing token
        _LOGGER.warning("Unreadable application token file (%s): ignored", err)
        file_data = (None, None, None)
    app_token, _track_id, file_app_desc = file_data
    token_usable = (
        app_token is not None
        and (file_app_desc or {}).get("app_id") == api.app_desc["app_id"]
    )
    if not token_usable and not request_token:
        raise AppTokenMissingError(f"No valid application token for {host}")

    # One kept-alive connection, requests spaced: see logic/pacing.py
    session = ClientSession(
        connector=TCPConnector(ssl=ssl_ctx, keepalive_timeout=KEEPALIVE_TIMEOUT),
        trace_configs=[pacing_trace(RequestPacer())],
    )
    api._session = session  # noqa: SLF001 - read by Freepybox.close()
    base_url = api._get_base_url(host, str(port), api.api_version)  # noqa: SLF001
    _LOGGER.debug("Connecting to Freebox at %s", base_url)
    try:
        if not token_usable:
            app_token = await _async_request_token(hass, api, base_url)
        assert app_token is not None
        access = CheckedAccess(
            session, base_url, app_token, api.app_desc["app_id"], api.timeout
        )
    except BaseException:
        await session.close()
        raise
    api._access = access  # noqa: SLF001 - read by Freepybox and the event listener
    _attach_sub_apis(api, access)
    _LOGGER.debug("Freebox API ready at %s", base_url)
