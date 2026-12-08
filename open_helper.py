"""Non-blocking replacement for ``Freepybox.open()`` (HTTPS session and app token).

Upstream ``open()`` builds its SSL context and reads/writes the token file
synchronously, which blocks the event loop. This module runs those steps in
the executor and mirrors the rest of the upstream implementation; it has to
use a few private helpers of ``freebox_api`` for that (marked ``SLF001``).
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import ssl
from typing import Any

from aiohttp import ClientSession, TCPConnector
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


class AppTokenMissing(AuthorizationError):
    """No usable application token, and requesting one was not allowed."""


def _build_ssl_context() -> ssl.SSLContext:
    """Trust the system CAs plus the Freebox CA bundle shipped with freebox_api.

    Hostname verification stays enabled. ``VERIFY_X509_STRICT`` (default since
    Python 3.13) is cleared: the Freebox CA certificates do not meet its
    stricter extension requirements.
    """
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cafile=CERTIFICATES)
    ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return ctx


async def _async_request_token(
    hass: HomeAssistant, api: Freepybox, base_url: str
) -> str:
    """Ask the box for a new application token and save it.

    The user must accept the request on the Freebox front panel.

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

    Without a usable token and when ``request_token`` is True, the box shows
    an authorisation request (see :func:`_async_request_token`). Only flows
    where the user is present (config flow, reauthentication) may do that: at
    startup, ``request_token=False`` raises :class:`AppTokenMissing` instead.

    A saved token stays valid when only the descriptive fields of the
    application (device name, version) changed: it is bound to ``app_id``.

    Raises:
        InvalidTokenError: the application descriptor is invalid.
        AppTokenMissing: no usable token and ``request_token`` is False.
        AuthorizationError: the request was denied or timed out on the box.
        HttpRequestError, aiohttp.ClientError: the box could not be reached.

    On error the HTTP session is closed and ``api`` must not be used.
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
        raise AppTokenMissing(f"No valid application token for {host}")

    session = ClientSession(
        connector=TCPConnector(ssl=ssl_ctx, enable_cleanup_closed=True)
    )
    api._session = session  # noqa: SLF001 - read by Freepybox.close()
    base_url = api._get_base_url(host, port, api.api_version)  # noqa: SLF001
    _LOGGER.debug("Connecting to Freebox at %s", base_url)
    try:
        if not token_usable:
            app_token = await _async_request_token(hass, api, base_url)
        assert app_token is not None
        access = Access(
            session, base_url, app_token, api.app_desc["app_id"], api.timeout
        )
    except BaseException:
        await session.close()
        raise
    api._access = access  # noqa: SLF001 - read by Freepybox and the event listener
    _attach_sub_apis(api, access)
    _LOGGER.debug("Freebox API ready at %s", base_url)
