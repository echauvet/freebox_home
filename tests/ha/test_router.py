"""Router: helpers, polling loops, pushed events, fast refresh and errors."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import timedelta
import logging
from pathlib import Path
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.freebox_home.box.api import (
    async_close_api,
    async_secure_token,
    get_api,
)
from custom_components.freebox_home.const import DOMAIN
from custom_components.freebox_home.logic.nodes import node_signature
from custom_components.freebox_home.logic.polling import (
    ALARM_DETAIL_INTERVAL,
    HOME_EVENT_CANDIDATES,
    HOME_VALUE_EVENT,
    PERMISSIONS_RECHECK_INTERVAL,
    SYSTEM_INTERVAL,
    UNREACHABLE_INTERVAL,
)
from custom_components.freebox_home.logic.validation import (
    CONF_POLL_CALLS_INTERVAL,
    CONF_POLL_HOSTS_INTERVAL,
)
from freebox_api import Freepybox
from freebox_api.exceptions import AuthorizationError, HttpRequestError
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from homeassistant.components.alarm_control_panel import AlarmControlPanelState
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.const import CONF_HOST, CONF_PORT, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.util import dt as dt_util

from .conftest import async_poll
from .const import (
    ALARM_ID,
    BASIC_SHUTTER_ID,
    HOST,
    HOST_MAC,
    MAC,
    PIR_ID,
    PORT,
    SHUTTER_ID,
    SYSTEM_CONFIG,
)

NODEV = HttpRequestError(
    'Request failed (APIResponse: {"success": false, "error_code": "nodev"})'
)
REFUSED_TOKEN = AuthorizationError(
    'Starting session failed (APIResponse: {"success": false, '
    '"error_code": "invalid_token"})'
)


def _node(api: MagicMock, node_id: int) -> dict[str, Any]:
    return next(node for node in api.nodes if node["id"] == node_id)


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


async def test_bridge_mode(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> None:
    """In bridge mode only the router is tracked, and hosts are not asked again."""
    mock_api.lan.get_hosts_list.side_effect = NODEV
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    router = config_entry.runtime_data
    assert not router.supports_hosts
    assert list(router.devices) == [MAC]
    await async_poll(hass, config_entry, "hosts")
    mock_api.lan.get_hosts_list.assert_awaited_once()


async def test_every_request_failing(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Failing data sets are logged: the entry still loads, values unknown."""
    error = HttpRequestError("busy")
    for method in (
        mock_api.lan.get_hosts_list,
        mock_api.connection.get_status,
        mock_api.call.get_calls_log,
        mock_api.storage.get_disks,
        mock_api.storage.get_raids,
        mock_api.switch.get_status,
        mock_api.get_permissions,
        mock_api.wifi.get_global_config,
        mock_api.wifi.get_bss,
        mock_api.player.get_players,
    ):
        method.side_effect = error
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    router = config_entry.runtime_data
    assert router.supports_raid
    # A box refusing the LAN ports from the start does not have them
    assert not router.supports_lan_ports
    assert "lan_ports" not in router.poll_intervals
    assert router.wifi_enabled is None
    assert hass.states.get("switch.freebox_delta_wi_fi").state == "unknown"
    # Optional lists refused at discovery: no entity, marked unsupported
    assert not router.features.bss
    assert not router.features.players
    assert {"bss", "players"} <= router.features.unsupported

    # Permissions known (checked again a minute later), then the node list fails
    mock_api.get_permissions.side_effect = None
    router.home._permissions_checked_at -= PERMISSIONS_RECHECK_INTERVAL
    mock_api.home.get_home_nodes.side_effect = TimeoutError
    await async_poll(hass, config_entry, "home")
    assert router.home.granted
    assert not router.home.nodes


async def test_lan_ports_refused_after_startup(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Ports never read, then refused: unsupported, never requested again."""
    mock_api.switch.get_status.side_effect = TimeoutError
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    router = config_entry.runtime_data
    assert router.supports_lan_ports

    mock_api.switch.get_status.side_effect = HttpRequestError("Unknown function")
    await async_poll(hass, config_entry, "lan_ports")
    assert not router.supports_lan_ports
    mock_api.switch.get_status.reset_mock()
    await async_poll(hass, config_entry, "lan_ports")
    mock_api.switch.get_status.assert_not_awaited()


async def test_transient_errors_after_startup(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Errors on data already known keep the previous values."""
    router = init_integration.runtime_data
    mock_api.storage.get_raids.side_effect = HttpRequestError("busy")
    mock_api.switch.get_status.side_effect = HttpRequestError("busy")
    await async_poll(hass, init_integration, "storage", "lan_ports")
    assert router.supports_raid
    assert router.supports_lan_ports
    mock_api.storage.get_raids.side_effect = TimeoutError
    mock_api.switch.get_status.side_effect = TimeoutError
    await async_poll(hass, init_integration, "storage", "lan_ports")
    assert router.raids
    assert router.lan_ports

    mock_api.storage.get_raids.side_effect = HttpRequestError("Unknown function")
    await async_poll(hass, init_integration, "storage")
    assert not router.supports_raid


async def test_home_permission_issue(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A repair issue is shown while the home permission is missing."""
    mock_api.get_permissions.return_value = {"home": False}
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    issue_id = f"home_permission_{config_entry.entry_id}"
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, issue_id) is not None
    assert hass.states.get("cover.cuisine") is None

    # Granted in Freebox OS: not asked again within the minute
    mock_api.get_permissions.reset_mock()
    mock_api.get_permissions.return_value = {"home": True}
    await async_poll(hass, config_entry, "home")
    mock_api.get_permissions.assert_not_awaited()
    assert issues.async_get_issue(DOMAIN, issue_id) is not None

    # A minute later: the issue goes, the devices come
    config_entry.runtime_data.home._permissions_checked_at -= (
        PERMISSIONS_RECHECK_INTERVAL
    )
    await async_poll(hass, config_entry, "home")
    assert issues.async_get_issue(DOMAIN, issue_id) is None
    assert hass.states.get("cover.cuisine") is not None


async def test_without_home_automation(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Boxes without home automation never ask for home nodes."""
    mock_api.system.get_config.return_value = {
        **SYSTEM_CONFIG,
        "model_info": {"pretty_name": "Freebox Pop", "has_home_automation": False},
    }
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    router = config_entry.runtime_data
    assert "home" not in router.poll_intervals
    mock_api.home.get_home_nodes.assert_not_awaited()


async def test_poll_loop_errors(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_api: MagicMock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An unexpected error is logged once with its trace, until recovery."""
    mock_api.wifi.get_global_config.side_effect = RuntimeError("bug")
    await async_poll(hass, init_integration, "wifi")
    await async_poll(hass, init_integration, "wifi")
    errors = [
        record
        for record in caplog.records
        if record.levelno == logging.ERROR and "polling wifi" in record.message
    ]
    assert len(errors) == 1

    mock_api.wifi.get_global_config.side_effect = None
    with caplog.at_level(logging.INFO):
        await async_poll(hass, init_integration, "wifi")
    assert "Polling wifi works again" in caplog.text


async def test_poll_intervals_from_options(
    hass: HomeAssistant, mock_api: MagicMock
) -> None:
    """The polling options set the interval of each group."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=HOST,
        data={CONF_HOST: HOST, CONF_PORT: PORT},
        options={CONF_POLL_CALLS_INTERVAL: 60, CONF_POLL_HOSTS_INTERVAL: 15},
        minor_version=4,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    intervals = entry.runtime_data.poll_intervals
    assert intervals["calls"] == 60
    assert intervals["hosts"] == 15
    assert intervals["storage"] == 1800  # default

    mock_api.call.get_calls_log.reset_mock()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await async_poll(hass, entry)
    mock_api.call.get_calls_log.assert_awaited()
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_poll_intervals(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Groups also run on their own after their interval."""
    mock_api.call.get_calls_log.reset_mock()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=301))
    await async_poll(hass, init_integration)
    mock_api.call.get_calls_log.assert_awaited()


async def test_box_unreachable_then_back(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """While the box is down only the system group polls; it wakes the others back."""
    mock_api.system.get_config.side_effect = HttpRequestError("down")
    await async_poll(hass, init_integration, "system")
    await async_poll(hass, init_integration, "system")
    mock_api.wifi.get_global_config.reset_mock()
    await async_poll(hass, init_integration, "wifi")
    mock_api.wifi.get_global_config.assert_not_awaited()

    mock_api.system.get_config.side_effect = None
    await async_poll(hass, init_integration, "system")
    await async_poll(hass, init_integration)
    mock_api.wifi.get_global_config.assert_awaited()


async def test_poll_without_answer_checks_the_box(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A poll without answer checks the box at once; while down, only every 30 s."""
    router = init_integration.runtime_data
    assert router.poll_intervals["system"] == SYSTEM_INTERVAL

    # Refused request: the box answers, nothing else is checked
    mock_api.system.get_config.reset_mock()
    mock_api.home.get_home_nodes.side_effect = HttpRequestError("busy")
    await async_poll(hass, init_integration, "home")
    mock_api.system.get_config.assert_not_awaited()

    # No answer: the system group runs now and finds the box down
    mock_api.home.get_home_nodes.side_effect = TimeoutError
    mock_api.system.get_config.side_effect = TimeoutError
    await async_poll(hass, init_integration, "home")
    await async_poll(hass, init_integration)
    mock_api.system.get_config.assert_awaited()
    assert not router.available
    assert hass.states.get("cover.cuisine").state == STATE_UNAVAILABLE
    assert router.poll_intervals["system"] == UNREACHABLE_INTERVAL

    # Back: normal rate again
    mock_api.home.get_home_nodes.side_effect = None
    mock_api.system.get_config.side_effect = None
    await async_poll(hass, init_integration, "system")
    await async_poll(hass, init_integration)
    assert router.available
    assert router.poll_intervals["system"] == SYSTEM_INTERVAL
    assert hass.states.get("cover.cuisine").state != STATE_UNAVAILABLE


async def test_firmware_update_followed(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A new firmware reaches the device and the tracker without a reload."""
    router = init_integration.runtime_data
    device = dr.async_get(hass).async_get(router.device_id)
    assert device.sw_version == SYSTEM_CONFIG["firmware_version"]

    mock_api.system.get_config.return_value = dict(
        SYSTEM_CONFIG, firmware_version="4.9.1"
    )
    await async_poll(hass, init_integration, "system")
    assert dr.async_get(hass).async_get(router.device_id).sw_version == "4.9.1"
    assert router.devices[router.mac]["attrs"]["firmware_version"] == "4.9.1"


def _events_key(entry: MockConfigEntry) -> str:
    return f"{DOMAIN}.{entry.entry_id}.events"


async def test_refused_events_restored(
    hass: HomeAssistant,
    mock_api: MagicMock,
    config_entry: MockConfigEntry,
    hass_storage: dict[str, Any],
) -> None:
    """Events refused under the same firmware are not offered again."""
    key = _events_key(config_entry)
    hass_storage[key] = {
        "version": 1,
        "key": key,
        "data": {
            "firmware": SYSTEM_CONFIG["firmware_version"],
            "rejected": list(HOME_EVENT_CANDIDATES),
        },
    }
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.runtime_data.events.rejected == set(HOME_EVENT_CANDIDATES)
    assert await hass.config_entries.async_unload(config_entry.entry_id)


@pytest.mark.parametrize(
    "data",
    [
        {"firmware": "4.8.0", "rejected": [HOME_VALUE_EVENT]},  # older firmware
        {"firmware": SYSTEM_CONFIG["firmware_version"], "rejected": "bad"},
    ],
)
async def test_refused_events_asked_again(
    hass: HomeAssistant,
    mock_api: MagicMock,
    config_entry: MockConfigEntry,
    hass_storage: dict[str, Any],
    data: dict[str, Any],
) -> None:
    """After a firmware update (or unreadable data), every event is asked again."""
    key = _events_key(config_entry)
    hass_storage[key] = {"version": 1, "key": key, "data": data}
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert not config_entry.runtime_data.events.rejected
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_refused_events_saved(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_api: MagicMock,
    hass_storage: dict[str, Any],
) -> None:
    """A refusal is saved with the firmware; a firmware update forgets them."""
    router = init_integration.runtime_data
    key = _events_key(init_integration)
    router.events.rejected.add(HOME_VALUE_EVENT)
    router._save_rejected_events()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done()
    assert hass_storage[key]["data"] == {
        "firmware": SYSTEM_CONFIG["firmware_version"],
        "rejected": [HOME_VALUE_EVENT],
    }

    mock_api.system.get_config.return_value = dict(
        SYSTEM_CONFIG, firmware_version="4.9.1"
    )
    await async_poll(hass, init_integration, "system")
    assert not router.events.rejected
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done()
    assert hass_storage[key]["data"] == {"firmware": "4.9.1", "rejected": []}


async def test_poll_waiting_while_the_box_goes_down(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A group waiting for the lock skips its poll once the box is found down."""
    router = init_integration.runtime_data
    mock_api.home.get_home_nodes.reset_mock()
    async with router._api_lock:
        router.wake_group("home")
        for _ in range(3):
            await asyncio.sleep(0)  # the home loop now waits for the lock
        router.available = False
    await async_poll(hass, init_integration)
    mock_api.home.get_home_nodes.assert_not_awaited()
    router.available = True


async def test_token_revoked(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A token revoked while running starts reauthentication."""
    mock_api.system.get_config.side_effect = REFUSED_TOKEN
    await async_poll(hass, init_integration, "system")
    await hass.async_block_till_done()
    assert hass.states.get("cover.cuisine").state == STATE_UNAVAILABLE
    assert any(
        flow["context"]["source"] == SOURCE_REAUTH
        for flow in hass.config_entries.flow.async_progress()
    )


async def test_lan_host_events(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Pushed presence updates the trackers, and creates new ones."""
    router = init_integration.runtime_data
    router._on_lan_host_event(
        "lan_host_l3addr_unreachable", {"l2ident": {"id": HOST_MAC}}
    )
    await hass.async_block_till_done()
    assert hass.states.get("device_tracker.telephone").state == "not_home"

    # The host's own flag wins over the event name
    router._on_lan_host_event(
        "lan_host_l3addr_unreachable",
        {"l2ident": {"id": HOST_MAC}, "active": True},
    )
    router._on_lan_host_event(
        "lan_host_l3addr_reachable",
        {"l2ident": {"id": "CC:00:00:00:00:04"}, "primary_name": "Console"},
    )
    await hass.async_block_till_done()
    assert hass.states.get("device_tracker.telephone").state == "home"
    assert hass.states.get("device_tracker.console").state == "home"

    # A host pushed while the list is fetched is fresher than the list
    async def _hosts_with_event() -> list[dict[str, Any]]:
        router._on_lan_host_event(
            "lan_host_l3addr_reachable", {"l2ident": {"id": "CC:00:00:00:00:04"}}
        )
        return [{"l2ident": {"id": "CC:00:00:00:00:04"}, "active": False}]

    mock_api.lan.get_hosts_list.side_effect = _hosts_with_event
    await async_poll(hass, init_integration, "hosts")
    assert hass.states.get("device_tracker.console").state == "home"
    mock_api.lan.get_hosts_list.side_effect = None

    # Events without usable host, or about the router: full refresh
    mock_api.lan.get_hosts_list.reset_mock()
    router._on_lan_host_event("lan_host_l3addr_reachable", {"l2ident": {"id": MAC}})
    router._on_lan_host_event("lan_host_l3addr_reachable", "garbage")
    await async_poll(hass, init_integration)
    mock_api.lan.get_hosts_list.assert_awaited()


async def test_home_events(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A pushed home event refreshes its node; others refresh the list."""
    router = init_integration.runtime_data
    router.events.connected = True
    router._on_events_connection(True)
    assert not router.home_pushed
    pir = _node(mock_api, PIR_ID)
    pir["show_endpoints"][0]["value"] = False
    mock_api.home.get_home_node.reset_mock()
    async with router._api_lock:  # the refresh waits for the box
        router._on_home_event(HOME_VALUE_EVENT, {"node_id": PIR_ID, "value": False})
        assert PIR_ID in router.home._node_event_tasks
        # A second event during the refresh: refreshed once more, same task
        router._on_home_event(HOME_VALUE_EVENT, {"node_id": PIR_ID, "value": False})
        assert len(router.home._node_event_tasks) == 1
    assert router.home_pushed
    await asyncio.gather(*router.home._node_event_tasks.values())
    assert not router.home._node_event_tasks
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.detecteur").state == "on"
    assert mock_api.home.get_home_node.await_count == 2

    mock_api.home.get_home_nodes.reset_mock()
    router._on_home_event("home_node_status_changed", {"id": 999})
    await async_poll(hass, init_integration)
    mock_api.home.get_home_nodes.assert_awaited()

    router.events.connected = False
    router._on_events_connection(False)
    assert not router.home_pushed


async def test_alarm_detail_spared(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """The alarm detail is fetched at most every 30 s, or when a sensor changes."""
    router = init_integration.runtime_data
    alarm = "alarm_control_panel.alarme"
    mock_api.home.get_home_node.reset_mock()
    # The list says "armed": not trusted for the alarm state.
    _node(mock_api, ALARM_ID)["show_endpoints"][4]["value"] = "alarm1_armed"
    await async_poll(hass, init_integration, "home")
    mock_api.home.get_home_node.assert_not_awaited()
    assert hass.states.get(alarm).state == AlarmControlPanelState.DISARMED

    # A sensor of the alarm changes: the detail is fetched at once.
    _node(mock_api, PIR_ID)["show_endpoints"][0]["value"] = False
    await async_poll(hass, init_integration, "home")
    mock_api.home.get_home_node.assert_awaited_once_with(ALARM_ID)
    assert hass.states.get(alarm).state == AlarmControlPanelState.ARMED_AWAY

    # 30 s later, without any change: fetched again.
    mock_api.home.get_home_node.reset_mock()
    router.home._alarm_detail_at -= ALARM_DETAIL_INTERVAL
    await async_poll(hass, init_integration, "home")
    mock_api.home.get_home_node.assert_awaited_once_with(ALARM_ID)


async def test_node_refresh_errors(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_api: MagicMock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failing node refresh is logged and never raises."""
    router = init_integration.runtime_data
    mock_api.home.get_home_node.side_effect = HttpRequestError("busy")
    await router.home.async_refresh_node(PIR_ID)
    mock_api.home.get_home_node.side_effect = RuntimeError("bug")
    await router.home.async_refresh_node(PIR_ID)
    assert "Unexpected error refreshing home node" in caplog.text


async def test_nodes_appear_disappear_renamed(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Nodes are added, made unavailable when gone, renamed with the app."""
    shutter = _node(mock_api, SHUTTER_ID)
    shutter["label"] = "Cuisine Est"
    mock_api.nodes.append({"label": "no id"})
    await async_poll(hass, init_integration, "home")
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{MAC}-node_{SHUTTER_ID}"), init_integration.entry_id
    )
    assert device.name == "Cuisine Est"

    mock_api.nodes.remove(shutter)
    await async_poll(hass, init_integration, "home")
    assert hass.states.get("cover.cuisine").state == STATE_UNAVAILABLE


async def test_fast_refresh(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """After a command the node is followed until the target is reached."""
    router = init_integration.runtime_data
    await hass.services.async_call(
        "cover",
        "set_cover_position",
        {"entity_id": "cover.cuisine", "position": 0},
        blocking=True,
    )
    assert router.home.fast_refresh_node_ids == [SHUTTER_ID]
    _node(mock_api, SHUTTER_ID)["show_endpoints"][0]["value"] = 100
    task = router.home._fast_refresh_tasks[SHUTTER_ID]
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=3))
    await task
    await hass.async_block_till_done()
    assert router.home.fast_refresh_node_ids == []
    assert hass.states.get("cover.cuisine").state == "closed"

    # Started without a command: compares with the current state
    router.home.start_fast_refresh(PIR_ID)
    router.home.start_fast_refresh(PIR_ID)  # restarts
    assert router.home.fast_refresh_node_ids == [PIR_ID]
    router.home.stop_fast_refresh(PIR_ID)
    await asyncio.sleep(0)
    assert router.home.fast_refresh_node_ids == []


async def test_unknown_router_data_left_empty(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Data the box does not return is None, not an English placeholder."""
    mock_api.connection.get_status.return_value = {"state": "up"}
    await async_poll(hass, init_integration, "system")
    attributes = hass.states.get("device_tracker.freebox_delta").attributes
    assert attributes["IPv4"] is None
    assert attributes["connection_type"] is None

    # No connection data at all: the last known values are kept
    router = init_integration.runtime_data
    mock_api.connection.get_status.return_value = None
    await async_poll(hass, init_integration, "system")
    assert router.sensors_connection["state"] == "up"


async def test_translated_device_names(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Disks and unnamed hosts get a device name from the translations."""
    registry = dr.async_get(hass)
    disk = registry.async_get_device_by_identifier(
        (DOMAIN, f"{MAC}-disk_1000"), init_integration.entry_id
    )
    assert disk.name == "Disk 1000"
    host = registry.async_get_device_by_connection(
        (dr.CONNECTION_NETWORK_MAC, "aa:00:00:00:00:02"), init_integration.entry_id
    )
    assert host.name == "Unknown device"


async def test_io_homecontrol_hang_reported(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Two io moves without reaction: an issue, but no reboot unless enabled."""
    router = init_integration.runtime_data
    issue_id = f"io_homecontrol_{init_integration.entry_id}"
    issues = ir.async_get(hass)
    await router.home._record_io_command(SHUTTER_ID, False)
    assert issues.async_get_issue(DOMAIN, issue_id) is None
    await router.home._record_io_command(SHUTTER_ID, False)
    issue = issues.async_get_issue(DOMAIN, issue_id)
    assert issue.translation_key == "io_homecontrol_unresponsive"
    mock_api.system.reboot.assert_not_awaited()
    # A device reacts again: the issue goes away.
    await router.home._record_io_command(SHUTTER_ID, True)
    assert issues.async_get_issue(DOMAIN, issue_id) is None


@pytest.mark.parametrize(
    ("uptime", "rebooted"), [(48 * 3600, True), (3600, False), (None, False)]
)
async def test_io_homecontrol_hang_reboots(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_api: MagicMock,
    uptime: int | None,
    rebooted: bool,
) -> None:
    """With the option on, the box is rebooted, never right after a boot."""
    router = init_integration.runtime_data
    router.options = replace(router.options, auto_reboot=True)
    router._uptime = None if uptime is None else (uptime, time.monotonic())
    await router.home._record_io_command(SHUTTER_ID, False)
    await router.home._record_io_command(SHUTTER_ID, False)
    issue = ir.async_get(hass).async_get_issue(
        DOMAIN, f"io_homecontrol_{init_integration.entry_id}"
    )
    assert issue.translation_key == (
        "io_homecontrol_rebooted" if rebooted else "io_homecontrol_unresponsive"
    )
    assert mock_api.system.reboot.await_count == int(rebooted)
    assert router.home.io_health.hung(time.monotonic()) is not rebooted


async def test_io_homecontrol_reboot_failure(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_api: MagicMock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A reboot the box refuses is logged, never raised."""
    router = init_integration.runtime_data
    router.options = replace(router.options, auto_reboot=True)
    router._uptime = (48 * 3600, time.monotonic())
    mock_api.system.reboot.side_effect = HttpRequestError("busy")
    await router.home._record_io_command(SHUTTER_ID, False)
    await router.home._record_io_command(SHUTTER_ID, False)
    assert "Automatic reboot of Freebox" in caplog.text


@pytest.mark.parametrize(
    ("node_id", "expect_change", "moves", "recorded"),
    [
        (SHUTTER_ID, True, False, [False]),  # io, asked to move, never moved
        (SHUTTER_ID, True, True, [True]),  # io, moved
        (SHUTTER_ID, False, False, []),  # already at its target, or a stop
        (BASIC_SHUTTER_ID, True, False, []),  # not io-homecontrol
    ],
)
async def test_fast_refresh_records_io_reactions(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_api: MagicMock,
    node_id: int,
    expect_change: bool,
    moves: bool,
    recorded: list[bool],
) -> None:
    """Only a move asked of an io device tells about its radio stack."""
    router = init_integration.runtime_data
    router.options = replace(router.options, temp_refresh_duration=0)
    record = AsyncMock()

    async def _sleep(_delay: float) -> None:
        if moves:
            _node(mock_api, node_id)["show_endpoints"][0]["value"] = 55

    with (
        patch.object(router.home, "_record_io_command", record),
        patch("custom_components.freebox_home.box.home.asyncio.sleep", _sleep),
    ):
        await router.home._fast_refresh_loop(
            node_id,
            True,
            None,
            node_signature(router.home.nodes[node_id]),
            expect_change,
        )
    assert [call.args[1] for call in record.await_args_list] == recorded
    assert uptime_known(router)


def uptime_known(router: Any) -> bool:
    """The box uptime is read from the system data (3600 s in the fixture)."""
    return router.uptime is not None and router.uptime >= 3600
