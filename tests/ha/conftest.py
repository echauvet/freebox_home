"""Fixtures of the Home Assistant tests: a mocked Freebox and a config entry.

The repository is the integration folder itself: it is exposed to Home
Assistant as ``custom_components.freebox_home`` through a symlink in a
temporary folder, put first on ``sys.path``.
"""

from __future__ import annotations

from collections.abc import Generator
import copy
from pathlib import Path
import sys
import tempfile
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

_REPOSITORY = Path(__file__).resolve().parents[2]
_ROOT = Path(tempfile.mkdtemp(prefix="freebox_home_tests_"))
(_ROOT / "custom_components").mkdir()
(_ROOT / "custom_components" / "__init__.py").touch()
(_ROOT / "custom_components" / "freebox_home").symlink_to(_REPOSITORY)
sys.path.insert(0, str(_ROOT))

# pylint: disable=wrong-import-position
from custom_components.freebox_home.const import DOMAIN  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from homeassistant.const import CONF_HOST, CONF_PORT  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402

from .const import (  # noqa: E402
    CALLS,
    CONNECTION_STATUS,
    DISKS,
    HOME_NODES,
    HOST,
    HOSTS,
    LAN_PORT_STATS,
    LAN_PORTS,
    PERMISSIONS,
    PORT,
    RAIDS,
    SYSTEM_CONFIG,
    WIFI_CONFIG,
)

PACKAGE = "custom_components.freebox_home"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load integrations from custom_components in every test."""


@pytest.fixture(autouse=True)
def config_dir(hass: HomeAssistant, tmp_path: Path) -> Path:
    """Write the application tokens in a temporary configuration folder."""
    hass.config.config_dir = str(tmp_path)
    return tmp_path


def build_api(token_file: Path) -> MagicMock:
    """Mocked ``Freepybox`` answering like a Freebox Delta."""
    api = MagicMock()
    api.token_file = str(token_file)
    api._access = None
    api._session = None
    api.app_desc = {"app_id": "hass"}
    api.system.get_config = AsyncMock(return_value=copy.deepcopy(SYSTEM_CONFIG))
    api.system.reboot = AsyncMock()
    api.connection.get_status = AsyncMock(return_value=dict(CONNECTION_STATUS))
    api.call.get_calls_log = AsyncMock(return_value=copy.deepcopy(CALLS))
    api.call.mark_calls_log_as_read = AsyncMock()
    api.storage.get_disks = AsyncMock(return_value=copy.deepcopy(DISKS))
    api.storage.get_raids = AsyncMock(return_value=copy.deepcopy(RAIDS))
    api.switch.get_status = AsyncMock(return_value=copy.deepcopy(LAN_PORTS))
    api.switch.get_port_stats = AsyncMock(return_value=dict(LAN_PORT_STATS))
    api.lan.get_hosts_list = AsyncMock(return_value=copy.deepcopy(HOSTS))
    # Edited by tests, read by both home requests
    api.nodes = copy.deepcopy(HOME_NODES)

    async def _get_home_nodes() -> list[dict[str, Any]]:
        return copy.deepcopy(api.nodes)

    async def _get_home_node(node_id: int) -> dict[str, Any] | None:
        for node in api.nodes:
            if node["id"] == node_id:
                return copy.deepcopy(node)
        return None

    api.home.get_home_nodes = AsyncMock(side_effect=_get_home_nodes)
    api.home.get_home_node = AsyncMock(side_effect=_get_home_node)
    api.home.set_home_endpoint_value = AsyncMock()
    api.wifi.get_global_config = AsyncMock(return_value=dict(WIFI_CONFIG))
    api.wifi.set_global_config = AsyncMock()
    api.get_permissions = AsyncMock(return_value=dict(PERMISSIONS))
    return api


@pytest.fixture
def mock_api(config_dir: Path) -> Generator[MagicMock]:
    """A mocked Freebox for the integration and its config flow.

    Opening the session is skipped and the WebSocket listener does nothing:
    they have their own tests.
    """
    api = build_api(config_dir / "token.conf")

    async def _get_api(hass: HomeAssistant, host: str, name: str | None = None):
        api.registration_name = name
        return api

    async def _no_events(self) -> None:
        return None

    with (
        patch(f"{PACKAGE}.get_api", side_effect=_get_api),
        patch(f"{PACKAGE}.config_flow.get_api", side_effect=_get_api),
        patch(f"{PACKAGE}.async_open_freebox", AsyncMock()) as open_setup,
        patch(f"{PACKAGE}.config_flow.async_open_freebox", AsyncMock()) as open_flow,
        patch(f"{PACKAGE}.router.FreeboxEventListener.run", _no_events),
    ):
        api.open_setup = open_setup
        api.open_flow = open_flow
        yield api


@pytest.fixture
def config_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Config entry of the mocked Freebox (not set up)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=HOST,
        unique_id=HOST,
        data={CONF_HOST: HOST, CONF_PORT: PORT},
        version=1,
        minor_version=3,
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def init_integration(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> MockConfigEntry:
    """Set up the integration with the mocked Freebox."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


async def async_poll(hass: HomeAssistant, entry: MockConfigEntry, *groups: str) -> None:
    """Run the polling loops of ``groups`` now and wait for them to finish."""
    router = entry.runtime_data
    for group in groups:
        router._wake_group(group)
    # The loops run as background tasks, which block_till_done does not wait.
    for _ in range(3):
        await hass.async_block_till_done()
        async with router._api_lock:
            pass
    await hass.async_block_till_done()
