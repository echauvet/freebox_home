"""Freebox API session: client and token file, login check, logout."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from contextlib import suppress
import logging
from pathlib import Path
import shutil
import socket
from typing import Any

import aiohttp
from custom_components.freebox_home.const import (
    API_VERSION,
    APP_DESC,
    STORAGE_KEY,
    STORAGE_VERSION,
    TOKEN_DIR_MODE,
    TOKEN_FILE_MODE,
)
from custom_components.freebox_home.logic.utilities import (
    api_error_code,
    error_text,
    is_token_refused,
)
from freebox_api import Freepybox
from freebox_api.exceptions import AuthorizationError, HttpRequestError

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import slugify

_LOGGER = logging.getLogger(__name__)

# The box did not answer properly, including a refused login
FREEBOX_ERRORS: tuple[type[Exception], ...] = (
    AuthorizationError,
    HttpRequestError,
    aiohttp.ClientError,
    asyncio.TimeoutError,
)

# The box did not answer at all, or not with JSON (restarting...): it may be
# down, unlike a refused request (HttpRequestError, AuthorizationError).
CONNECTION_ERRORS: tuple[type[Exception], ...] = (
    aiohttp.ClientError,
    asyncio.TimeoutError,
)

# Bound on the logout sent when closing: the box may be the reason we close.
LOGOUT_TIMEOUT = 5


class FreeboxUnreachableError(HomeAssistantError):
    """The box does not answer (or the session is closed)."""


class FreeboxAuthError(FreeboxUnreachableError):
    """The box refuses the application token (revoked in Freebox OS)."""


async def async_get_system_config(api: Freepybox) -> Mapping[str, Any]:
    """System configuration of the box (must contain its ``mac``).

    Raises:
        FreeboxAuthError: the application token is refused.
        FreeboxUnreachableError: no answer, other login refusal, or garbage.
    """
    try:
        config = await api.system.get_config()
    except AuthorizationError as err:
        if is_token_refused(err):
            raise FreeboxAuthError(
                f"Freebox refused the application token: {error_text(err)}"
            ) from err
        raise FreeboxUnreachableError(
            f"Freebox login failed: {error_text(err)}"
        ) from err
    except FREEBOX_ERRORS as err:
        raise FreeboxUnreachableError(
            f"Error communicating with Freebox: {error_text(err)}"
        ) from err
    except (KeyError, ValueError) as err:
        # Malformed JSON, or a reply without "success"
        raise FreeboxUnreachableError(
            f"Unexpected answer from Freebox: {err!r}"
        ) from err
    if not isinstance(config, Mapping) or not config.get("mac"):
        raise FreeboxUnreachableError("Unexpected answer from Freebox (no system data)")
    return config


async def get_hosts_list_if_supported(
    fbx_api: Freepybox,
) -> tuple[bool, list[dict[str, Any]]]:
    """Return ``(supported, hosts)``; bridge mode (``nodev``) means unsupported.

    Raises:
        HttpRequestError: for any other API error.
    """
    try:
        hosts = await fbx_api.lan.get_hosts_list()
    except HttpRequestError as err:
        if api_error_code(err) == "nodev":
            _LOGGER.warning("Hosts list not supported (bridge mode?)")
            return False, []
        raise
    return True, hosts or []


def _secure_token_storage(token_file: Path) -> None:
    """Restrict the token folder and file to the owner (runs in the executor)."""
    with suppress(OSError):
        token_file.parent.chmod(TOKEN_DIR_MODE)
    if token_file.exists():
        try:
            token_file.chmod(TOKEN_FILE_MODE)
        except OSError as err:
            _LOGGER.warning(
                "Could not restrict permissions of %s: %s", token_file, error_text(err)
            )


def token_path(hass: HomeAssistant, host: str) -> Path:
    """Application token file of ``host``, in ``.storage/freebox_home/``."""
    return (
        Path(Store(hass, STORAGE_VERSION, STORAGE_KEY).path) / f"{slugify(host)}.conf"
    )


async def get_api(
    hass: HomeAssistant, host: str, registration_name: str | None = None
) -> Freepybox:
    """Create the (unopened) Freepybox client of ``host``.

    ``registration_name`` (default: this machine's host name) only labels the
    app in Freebox OS: a saved token stays valid when it changes.
    """
    token_file = token_path(hass, host)
    await hass.async_add_executor_job(
        lambda: token_file.parent.mkdir(
            mode=TOKEN_DIR_MODE, parents=True, exist_ok=True
        )
    )
    app_desc = {**APP_DESC, "device_name": registration_name or socket.gethostname()}
    return Freepybox(app_desc, token_file, API_VERSION)


async def async_remove_token(hass: HomeAssistant, host: str) -> None:
    """Delete the application token of ``host`` (refused by the box)."""
    await hass.async_add_executor_job(token_path(hass, host).unlink, True)


async def async_copy_token(hass: HomeAssistant, old_host: str, new_host: str) -> None:
    """Copy the token of ``old_host`` to ``new_host`` (same box), never overwriting."""
    source, target = token_path(hass, old_host), token_path(hass, new_host)

    def _copy() -> None:
        if source.exists() and not target.exists():
            shutil.copy2(source, target)

    await hass.async_add_executor_job(_copy)


async def async_close_api(api: Freepybox) -> None:
    """Log out (bounded) and close the HTTP session, whatever the box state.

    ``Freepybox.close()`` leaves the session open when the box does not answer.
    """
    access = getattr(api, "_access", None)
    if access is not None and access.session_token:
        with suppress(Exception):  # the session is closed below anyway
            async with asyncio.timeout(LOGOUT_TIMEOUT):
                await access.post("login/logout")
    session = getattr(api, "_session", None)
    if session is not None and not session.closed:
        await session.close()


async def async_secure_token(hass: HomeAssistant, api: Freepybox) -> None:
    """Make sure the application token of ``api`` is readable by its owner only."""
    await hass.async_add_executor_job(_secure_token_storage, Path(api.token_file))
