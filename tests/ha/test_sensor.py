"""Sensors: router, connection, fans, LAN ports, calls, disks and home nodes."""

from __future__ import annotations

from unittest.mock import MagicMock

from custom_components.freebox_home.api import HttpRequestError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .conftest import async_poll
from .const import DISKS, HOME_NODES, LAN_PORTS, PIR_ID


async def test_router_sensors(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Values read at startup, converted and translated."""
    states = {
        "sensor.freebox_delta_download_speed": "123.46",
        "sensor.freebox_delta_upload_speed": "6.54",
        "sensor.freebox_delta_connection_state": "up",
        "sensor.freebox_delta_ipv4_address": "82.64.0.1",
        "sensor.freebox_delta_ipv6_address": "2a01:e0a::1",
        "sensor.freebox_delta_download_bandwidth": "8000.0",
        "sensor.freebox_delta_upload_bandwidth": "700.0",
        "sensor.freebox_delta_temperature_cpu_m": "52",
        "sensor.freebox_delta_disque_dur": "38",
        "sensor.freebox_delta_ventilateur_1": "1800",
        "sensor.freebox_delta_missed_calls": "1",
        "sensor.disk_1000_freebox_free_space": "25.0",
        "sensor.freebox_delta_port_1_speed": "1000",
        "sensor.freebox_delta_salon_speed": STATE_UNKNOWN,
        "sensor.detecteur_battery": "90",
        "sensor.porte_battery": "70",
        "sensor.telecommande_last_action": "alarm_off",
    }
    for entity_id, state in states.items():
        assert hass.states.get(entity_id).state == state, entity_id
    missed = hass.states.get("sensor.freebox_delta_missed_calls")
    assert missed.attributes["2023-11-14T22:13:20+00:00"] == "Alice"
    # Temperatures keep long-term statistics
    cpu = hass.states.get("sensor.freebox_delta_temperature_cpu_m")
    assert cpu.attributes["state_class"] == "measurement"


async def test_updates_published(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A poll writes the new values; an unknown connection state reads unknown."""
    mock_api.connection.get_status.return_value = {"state": "weird", "rate_down": 0}
    mock_api.call.get_calls_log.return_value = []
    disks = [
        dict(DISKS[0], partitions=[dict(DISKS[0]["partitions"][0], free_bytes=500)])
    ]
    mock_api.storage.get_disks.return_value = disks
    await async_poll(hass, init_integration, "system", "calls", "storage")
    assert hass.states.get("sensor.freebox_delta_connection_state").state == (
        STATE_UNKNOWN
    )
    assert hass.states.get("sensor.freebox_delta_download_speed").state == "0.0"
    assert hass.states.get("sensor.freebox_delta_missed_calls").state == "0"
    assert hass.states.get("sensor.disk_1000_freebox_free_space").state == "50.0"


async def test_new_partition_added(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A disk plugged in after startup gets its sensors."""
    mock_api.storage.get_disks.return_value = [
        *DISKS,
        {"id": 2000, "partitions": [{"id": 5, "total_bytes": 0, "free_bytes": 0}]},
    ]
    await async_poll(hass, init_integration, "storage")
    assert hass.states.get("sensor.disk_2000_5_free_space").state == "0"


async def test_removed_storage_is_cleared(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A successful empty storage response removes stale data."""
    mock_api.storage.get_disks.return_value = []
    mock_api.storage.get_raids.return_value = []
    await async_poll(hass, init_integration, "storage")

    router = init_integration.runtime_data
    assert router.disks == {}
    assert router.raids == {}
    assert hass.states.get("sensor.disk_1000_freebox_free_space").state == (
        STATE_UNKNOWN
    )
    assert hass.states.get("binary_sensor.freebox_delta_raid_md0_degraded").state == (
        STATE_UNKNOWN
    )


async def test_new_lan_port_added(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A port appearing after startup gets its speed and link entities."""
    mock_api.switch.get_status.return_value = [
        *LAN_PORTS,
        {"id": 3, "link": "up", "speed": "2500"},
    ]
    await async_poll(hass, init_integration, "lan_ports")

    assert hass.states.get("sensor.freebox_delta_port_3_speed").state == "2500"
    assert hass.states.get("binary_sensor.freebox_delta_port_3_link").state == (
        STATE_ON
    )


async def test_removed_lan_port_is_cleared(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A successful response removes stale port and traffic data."""
    mock_api.switch.get_status.return_value = [LAN_PORTS[1]]
    await async_poll(hass, init_integration, "lan_ports")

    router = init_integration.runtime_data
    assert set(router.lan_ports) == {2}
    assert set(router.lan_port_stats) == set()


async def test_lan_port_traffic(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Traffic sensors are disabled by default; once enabled they are polled."""
    registry = er.async_get(hass)
    entity_id = "sensor.freebox_delta_port_1_received"
    assert registry.async_get(entity_id).disabled
    registry.async_update_entity(entity_id, disabled_by=None)
    registry.async_update_entity("sensor.freebox_delta_port_1_sent", disabled_by=None)
    await hass.config_entries.async_reload(init_integration.entry_id)
    await hass.async_block_till_done()
    await async_poll(hass, init_integration, "lan_ports")
    assert hass.states.get(entity_id).state == "1.5"
    mock_api.switch.get_port_stats.assert_awaited_with(1)

    mock_api.switch.get_port_stats.side_effect = HttpRequestError("busy")
    await async_poll(hass, init_integration, "lan_ports")
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE


async def test_keyfob_and_battery_updates(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Home node sensors follow the node data."""
    pir = next(node for node in mock_api.nodes if node["id"] == PIR_ID)
    pir["show_endpoints"][2]["value"] = 15
    await async_poll(hass, init_integration, "home")
    assert hass.states.get("sensor.detecteur_battery").state == "15"
    assert HOME_NODES[1]["show_endpoints"][2]["value"] == 90  # data not shared
