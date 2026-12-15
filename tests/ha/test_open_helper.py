"""Opening a Freebox session without blocking the event loop."""

from __future__ import annotations

from pathlib import Path
import time
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import ClientResponse, ClientResponseError
from custom_components.freebox_home.box.api import async_close_api
from custom_components.freebox_home.box.open_helper import (
    AppTokenMissingError,
    CheckedAccess,
    async_open_freebox,
    pacing_trace,
)
from custom_components.freebox_home.const import APP_DESC
from custom_components.freebox_home.logic.pacing import KEEPALIVE_TIMEOUT, RequestPacer
from freebox_api import Freepybox
from freebox_api.exceptions import AuthorizationError, InvalidTokenError
import pytest

from homeassistant.core import HomeAssistant

APP = {**APP_DESC, "device_name": "tests"}


def _api(tmp_path: Path, app_desc: dict[str, str] | None = None) -> Freepybox:
    return Freepybox(app_desc or APP, tmp_path / "token.conf", "v6")


async def test_open_with_saved_token(hass: HomeAssistant, tmp_path: Path) -> None:
    """A saved token of the same application is used without asking the box."""
    api = _api(tmp_path)
    api._writefile_app_token("secret", 42, APP, api.token_file)
    await async_open_freebox(hass, api, "box.fbxos.fr", 443, request_token=False)
    try:
        assert api._access.app_token == "secret"
        assert api._access.base_url == "https://box.fbxos.fr:443/api/v6/"
        assert api.home is not None
        assert api.system is not None
        # One connection kept alive, requests spaced
        assert api._session.connector._keepalive_timeout == KEEPALIVE_TIMEOUT
        assert len(api._session.trace_configs) == 1
    finally:
        await async_close_api(api)
    assert api._session.closed


def _access(response: MagicMock) -> CheckedAccess:
    """Access whose requests all get ``response``."""
    access = CheckedAccess(MagicMock(), "https://box/api/v6/", "token", "hass", 10)
    access.session_token = "session"
    access.session.get = AsyncMock(return_value=response)
    return access


async def test_non_json_answer_is_a_connection_error() -> None:
    """An error page (box restarting) fails like no answer, and is released."""
    page = MagicMock(spec=ClientResponse, content_type="text/html", status=502)
    with pytest.raises(ClientResponseError, match="unexpected text/html answer"):
        await _access(page).get("home/nodes")
    page.release.assert_called_once()


async def test_json_answer_returned() -> None:
    """A JSON answer gives its result, as upstream."""
    answer = MagicMock(spec=ClientResponse, content_type="application/json")
    answer.json = AsyncMock(return_value={"success": True, "result": [1]})
    assert await _access(answer).get("home/nodes") == [1]


async def test_pacing_trace() -> None:
    """A request just after another waits for the gap; the end is recorded."""
    pacer = RequestPacer(gap=10)
    trace = pacing_trace(pacer)
    with patch(
        "custom_components.freebox_home.box.open_helper.asyncio.sleep", AsyncMock()
    ) as sleep:
        for hook in trace.on_request_start:
            await hook(None, None, None)
        sleep.assert_not_awaited()  # first request
        for hook in trace.on_request_end:
            await hook(None, None, None)
        for hook in trace.on_request_start:
            await hook(None, None, None)
        sleep.assert_awaited_once()
        assert 9 < sleep.await_args.args[0] <= 10
        for hook in trace.on_request_exception:
            await hook(None, None, None)
    assert pacer.delay(time.monotonic() + 10) == 0  # gap over


@pytest.mark.parametrize("content", [None, "not json", '{"app_desc": {}}'])
async def test_no_usable_token(
    hass: HomeAssistant, tmp_path: Path, content: str | None
) -> None:
    """Missing, corrupt or foreign token: never asked for at startup."""
    api = _api(tmp_path)
    if content is not None:
        Path(api.token_file).write_text(content)
    with pytest.raises(AppTokenMissingError):
        await async_open_freebox(hass, api, "box.fbxos.fr", 443, request_token=False)
    assert getattr(api, "_session", None) is None


async def test_foreign_token(hass: HomeAssistant, tmp_path: Path) -> None:
    """A token saved for another application id is not used."""
    api = _api(tmp_path)
    api._writefile_app_token("secret", 42, {**APP, "app_id": "other"}, api.token_file)
    with pytest.raises(AppTokenMissingError):
        await async_open_freebox(hass, api, "box.fbxos.fr", 443, request_token=False)


async def test_invalid_descriptor(hass: HomeAssistant, tmp_path: Path) -> None:
    """An incomplete application descriptor is refused before connecting."""
    api = _api(tmp_path, {"app_id": "hass"})
    with pytest.raises(InvalidTokenError):
        await async_open_freebox(hass, api, "box.fbxos.fr", 443)


async def test_request_token_granted(hass: HomeAssistant, tmp_path: Path) -> None:
    """Without token, the box is asked; the token is saved once granted."""
    api = _api(tmp_path)
    with (
        patch.object(api, "_get_app_token", AsyncMock(return_value=("new", 7))),
        patch.object(
            api,
            "_get_authorization_status",
            AsyncMock(side_effect=["pending", "pending", "granted"]),
        ),
        patch(
            "custom_components.freebox_home.box.open_helper.asyncio.sleep", AsyncMock()
        ) as sleep,
    ):
        await async_open_freebox(hass, api, "box.fbxos.fr", 443)
    try:
        assert sleep.await_count == 2
        assert api._access.app_token == "new"
        assert api._readfile_app_token(api.token_file)[0] == "new"
    finally:
        await async_close_api(api)


async def test_request_token_denied(hass: HomeAssistant, tmp_path: Path) -> None:
    """A request denied on the box: error, and the session is closed."""
    api = _api(tmp_path)
    with (
        patch.object(api, "_get_app_token", AsyncMock(return_value=("new", 7))),
        patch.object(
            api, "_get_authorization_status", AsyncMock(return_value="denied")
        ),
        pytest.raises(AuthorizationError, match="denied"),
    ):
        await async_open_freebox(hass, api, "box.fbxos.fr", 443)
    assert api._session.closed
    assert not Path(api.token_file).exists()
