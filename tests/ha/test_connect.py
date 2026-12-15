"""API session helpers: token, opening, closing."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.freebox_home.api import FreeboxClient
from custom_components.freebox_home.box.connect import (
    async_close_api,
    async_secure_token,
    get_api,
)

from homeassistant.core import HomeAssistant

from .const import HOST


async def test_get_api(hass: HomeAssistant, config_dir: Path) -> None:
    """The client is named after this machine unless a name is given."""
    with patch(
        "custom_components.freebox_home.box.connect.socket.gethostname",
        return_value="ha-host",
    ):
        api = await get_api(hass, HOST)
    assert isinstance(api, FreeboxClient)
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
    """The client logs out, then the HTTP session closes."""
    session = MagicMock(closed=False, close=AsyncMock())
    api = MagicMock(session=session, close=AsyncMock())
    await async_close_api(api)
    api.close.assert_awaited_once()
    session.close.assert_awaited_once()

    # Never opened, or closed already
    for session in (None, MagicMock(closed=True, close=AsyncMock())):
        api = MagicMock(session=session, close=AsyncMock())
        await async_close_api(api)
        api.close.assert_awaited_once()
        if session is not None:
            session.close.assert_not_awaited()
