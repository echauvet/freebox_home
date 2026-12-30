"""Router: polling loops, availability, hosts, system, pushed events, refusals."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
import time
from typing import Any
from unittest.mock import MagicMock

from custom_components.freebox_home.api import AuthorizationError, HttpRequestError
from custom_components.freebox_home.const import DOMAIN
from custom_components.freebox_home.logic.polling import (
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
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.const import CONF_HOST, CONF_PORT, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .conftest import async_poll
from .const import HOST, HOST_MAC, MAC, PORT, SYSTEM_CONFIG

NODEV = HttpRequestError("No device", "nodev")


REFUSED_TOKEN = AuthorizationError("Invalid token", "invalid_token")


def _events_key(entry: MockConfigEntry) -> str:
    return f"{DOMAIN}.{entry.entry_id}.events"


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


async def test_forgotten_host(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A host the box forgot is away; one only known from events stays."""
    router = init_integration.runtime_data
    guest = {"l2ident": {"id": "AA:00:00:00:00:99"}, "active": True}
    router._on_lan_host_event("lan_host_l3addr_reachable", guest)
    assert hass.states.get("device_tracker.telephone").state == "home"

    known = mock_api.lan.get_hosts_list.return_value
    mock_api.lan.get_hosts_list.return_value = known[1:]
    # Pushed after the request: fresher than the list
    router._host_event_at[HOST_MAC] = time.monotonic() + 60
    await async_poll(hass, init_integration, "hosts")
    assert hass.states.get("device_tracker.telephone").state == "home"

    mock_api.lan.get_hosts_list.return_value = [{"primary_name": "no id"}, *known]
    await async_poll(hass, init_integration, "hosts")
    router._host_event_at.clear()
    mock_api.lan.get_hosts_list.return_value = known[1:]
    await async_poll(hass, init_integration, "hosts")
    assert hass.states.get("device_tracker.telephone").state == "not_home"
    assert HOST_MAC not in router.devices
    assert "AA:00:00:00:00:99" in router.devices

    # Back after its device was deleted: tracked again, without a reload
    registry = dr.async_get(hass)
    device = next(
        device
        for device in dr.async_entries_for_config_entry(
            registry, init_integration.entry_id
        )
        if (dr.CONNECTION_NETWORK_MAC, dr.format_mac(HOST_MAC)) in device.connections
    )
    registry.async_remove_device(device.id)
    await hass.async_block_till_done()
    assert hass.states.get("device_tracker.telephone") is None
    mock_api.lan.get_hosts_list.return_value = known
    await async_poll(hass, init_integration, "hosts")
    assert hass.states.get("device_tracker.telephone").state == "home"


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
    nodes = mock_api.home.get_home_nodes.side_effect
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
    mock_api.home.get_home_nodes.side_effect = nodes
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
