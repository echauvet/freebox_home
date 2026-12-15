"""API session helpers: token, opening, closing."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.freebox_home.box.api import (
    async_close_api,
    async_secure_token,
    get_api,
)
from freebox_api import Freepybox

from homeassistant.core import HomeAssistant

from .const import HOST


async def test_get_api(hass: HomeAssistant, config_dir: Path) -> None:
    """The client is named after this machine unless a name is given."""
    with patch(
        "custom_components.freebox_home.box.api.socket.gethostname",
        return_value="ha-host",
    ):
        api = await get_api(hass, HOST)
    assert isinstance(api, Freepybox)
    assert api.app_desc["device_name"] == "ha-host"
    assert api.app_desc["app_id"] == "hass"
    token_file = Path(api.token_file)
    assert token_file.parent.is_dir()
    assert token_file.name == "abcd1234_fbxos_fr.conf"

    api = await get_api(hass, HOST, "Maison")
    assert api.app_desc["device_name"] == "Maison"


async def test_secure_token(hass: HomeAssistant, config_dir: Path) -> None:
    """The token is made private; a failure is only logged."""
    token = config_dir / "tokens" / "box.conf"
    token.parent.mkdir()
    token.write_text("{}")
    token.chmod(0o644)
    api = MagicMock(token_file=str(token))
    await async_secure_token(hass, api)
    assert token.stat().st_mode & 0o777 == 0o600
    assert token.parent.stat().st_mode & 0o777 == 0o700

    with patch.object(Path, "chmod", side_effect=OSError("read-only")):
        await async_secure_token(hass, api)


async def test_close_api() -> None:
    """Logout for an open session (errors ignored), then the session closes."""
    session = MagicMock(closed=False, close=AsyncMock())
    access = MagicMock(session_token="token", post=AsyncMock(side_effect=OSError))
    api = MagicMock(_access=access, _session=session)
    await async_close_api(api)
    access.post.assert_awaited_once_with("login/logout")
    session.close.assert_awaited_once()

    # Closed already, never opened
    await async_close_api(MagicMock(_access=None, _session=MagicMock(closed=True)))
