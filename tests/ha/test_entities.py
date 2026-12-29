"""Binary sensors, covers, switches, buttons, alarm, camera and trackers."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
import time
from typing import Any
from unittest.mock import MagicMock, patch

from custom_components.freebox_home.api import (
    HttpRequestError,
    InsufficientPermissionsError,
)
from custom_components.freebox_home.const import DOMAIN
from custom_components.freebox_home.logic.validation import CONF_ALARM_CODE
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.components.alarm_control_panel import (
    DOMAIN as ALARM_DOMAIN,
    AlarmControlPanelState,
)
from homeassistant.components.camera import async_get_image, async_get_stream_source
from homeassistant.const import (
    ATTR_CODE,
    ATTR_ENTITY_ID,
    CONF_HOST,
    CONF_PORT,
    STATE_CLOSED,
    STATE_CLOSING,
    STATE_HOME,
    STATE_NOT_HOME,
    STATE_OFF,
    STATE_ON,
    STATE_OPEN,
    STATE_OPENING,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .conftest import async_poll
from .const import (
    ALARM_ID,
    BASIC_SHUTTER_ID,
    CAMERA_ID,
    HOST,
    PLUG_ID,
    PORT,
    RAIDS,
    SHUTTER_ID,
)


async def _call(
    hass: HomeAssistant, domain: str, service: str, entity_id: str, **data: Any
) -> None:
    await hass.services.async_call(
        domain, service, {ATTR_ENTITY_ID: entity_id, **data}, blocking=True
    )


def _node(api: MagicMock, node_id: int) -> dict[str, Any]:
    return next(node for node in api.nodes if node["id"] == node_id)


async def test_binary_sensors(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Motion and opening are inverted signals; ports and RAID from the router."""
    assert hass.states.get("binary_sensor.detecteur").state == STATE_OFF
    assert hass.states.get("binary_sensor.detecteur_tamper").state == STATE_OFF
    assert hass.states.get("binary_sensor.porte").state == STATE_ON
    assert hass.states.get("binary_sensor.freebox_delta_port_1_link").state == STATE_ON
    assert hass.states.get("binary_sensor.freebox_delta_salon_link").state == STATE_OFF
    raid = "binary_sensor.freebox_delta_raid_md0_degraded"
    assert hass.states.get(raid).state == STATE_OFF

    mock_api.storage.get_raids.return_value = [dict(RAIDS[0], degraded="?")]
    await async_poll(hass, init_integration, "storage")
    assert hass.states.get(raid).state == STATE_UNKNOWN


async def test_new_raid_added(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A RAID appearing after startup gets its degraded entity."""
    mock_api.storage.get_raids.return_value = [
        *RAIDS,
        {"id": 1, "name": "md1", "degraded": True},
    ]
    await async_poll(hass, init_integration, "storage")

    assert hass.states.get("binary_sensor.freebox_delta_raid_md1_degraded").state == (
        STATE_ON
    )


async def test_position_cover(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Positions are inverted; commands start a fast refresh of the node."""
    state = hass.states.get("cover.cuisine")
    assert state.state == STATE_OPEN
    assert state.attributes["current_position"] == 70
    assert hass.states.get("cover.fenetre").state == STATE_CLOSED

    router = init_integration.runtime_data
    await _call(hass, "cover", "set_cover_position", "cover.cuisine", position=40)
    mock_api.home.set_home_endpoint_value.assert_awaited_with(
        SHUTTER_ID, 2, {"value": 60}
    )
    assert router.home.fast_refresh_node_ids == [SHUTTER_ID]

    await _call(hass, "cover", "open_cover", "cover.cuisine")
    mock_api.home.set_home_endpoint_value.assert_awaited_with(
        SHUTTER_ID, 2, {"value": 0}
    )
    await _call(hass, "cover", "close_cover", "cover.cuisine")
    mock_api.home.set_home_endpoint_value.assert_awaited_with(
        SHUTTER_ID, 2, {"value": 100}
    )
    await _call(hass, "cover", "stop_cover", "cover.cuisine")
    mock_api.home.set_home_endpoint_value.assert_awaited_with(
        SHUTTER_ID, 3, {"value": True}
    )


async def test_cover_command_cancelled(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A command cancelled while it waits for the box: the cover is not moving."""
    async with init_integration.runtime_data._api_lock:
        task = hass.async_create_task(
            _call(hass, "cover", "close_cover", "cover.cuisine")
        )
        await asyncio.sleep(0)
        assert hass.states.get("cover.cuisine").state == STATE_CLOSING
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    mock_api.home.set_home_endpoint_value.assert_not_awaited()
    assert hass.states.get("cover.cuisine").state == STATE_OPEN


async def test_cover_failure_during_a_newer_command(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A late failure does not end the travel of the command sent since."""
    entity = "cover.cuisine"
    mock_api.home.set_home_endpoint_value.side_effect = [TimeoutError, None]
    async with init_integration.runtime_data._api_lock:
        first = hass.async_create_task(_call(hass, "cover", "close_cover", entity))
        await asyncio.sleep(0)
        second = hass.async_create_task(_call(hass, "cover", "close_cover", entity))
        await asyncio.sleep(0)
    with pytest.raises(HomeAssistantError):
        await first
    await second
    assert hass.states.get(entity).state == STATE_CLOSING


async def test_cover_motion(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Opening / closing from the command until the node is no longer followed."""
    home = init_integration.runtime_data.home
    signal = _node(mock_api, SHUTTER_ID)["show_endpoints"][0]
    clock = [time.monotonic()]

    async def report(freebox_position: int) -> str:
        clock[0] += 5
        signal["value"] = freebox_position
        await home.async_refresh_node(SHUTTER_ID)
        return hass.states.get("cover.cuisine").state

    with patch("custom_components.freebox_home.cover.time.monotonic", lambda: clock[0]):
        await _call(hass, "cover", "set_cover_position", "cover.cuisine", position=40)
        assert hass.states.get("cover.cuisine").state == STATE_CLOSING
        assert await report(50) == STATE_CLOSING
        assert await report(60) == STATE_OPEN  # target reached

        await _call(hass, "cover", "open_cover", "cover.cuisine")
        assert await report(30) == STATE_OPENING
        await _call(hass, "cover", "stop_cover", "cover.cuisine")
        assert hass.states.get("cover.cuisine").state == STATE_OPEN
        assert await report(28) == STATE_OPEN  # last position, no new travel

        # Blocked halfway: over when the node is no longer followed
        await _call(hass, "cover", "close_cover", "cover.cuisine")
        assert await report(50) == STATE_CLOSING
        home.stop_fast_refresh(SHUTTER_ID)
        assert await report(51) == STATE_OPEN

        mock_api.home.set_home_endpoint_value.side_effect = HttpRequestError("down")
        with pytest.raises(HomeAssistantError):
            await _call(hass, "cover", "open_cover", "cover.cuisine")
        assert hass.states.get("cover.cuisine").state == STATE_OPEN


async def test_basic_cover(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Up, down and stop for covers without position."""
    assert hass.states.get("cover.garage").state == STATE_CLOSED
    for service, endpoint_id in (
        ("open_cover", 2),
        ("close_cover", 3),
        ("stop_cover", 4),
    ):
        await _call(hass, "cover", service, "cover.garage")
        mock_api.home.set_home_endpoint_value.assert_awaited_with(
            BASIC_SHUTTER_ID, endpoint_id, {"value": True}
        )


async def test_command_errors(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Refused commands become translated errors."""
    mock_api.home.set_home_endpoint_value.side_effect = InsufficientPermissionsError(
        "denied"
    )
    with pytest.raises(HomeAssistantError) as err:
        await _call(hass, "cover", "open_cover", "cover.garage")
    assert err.value.translation_key == "missing_permission"

    mock_api.home.set_home_endpoint_value.side_effect = HttpRequestError("down")
    with pytest.raises(HomeAssistantError) as err:
        await _call(hass, "switch", "turn_on", "switch.prise_power")
    assert err.value.translation_key == "command_failed"


async def test_node_switch(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Boolean slots of home nodes."""
    assert hass.states.get("switch.prise_power").state == STATE_ON
    await _call(hass, "switch", "turn_off", "switch.prise_power")
    mock_api.home.set_home_endpoint_value.assert_awaited_with(
        PLUG_ID, 1, {"value": False}
    )
    await _call(hass, "switch", "turn_on", "switch.prise_power")
    mock_api.home.set_home_endpoint_value.assert_awaited_with(
        PLUG_ID, 1, {"value": True}
    )


async def test_wifi_switch(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """The Wi-Fi switch updates at once, then confirms with the box."""
    entity_id = "switch.freebox_delta_wi_fi"
    assert hass.states.get(entity_id).state == STATE_ON
    mock_api.wifi.get_global_config.return_value = {"enabled": False}
    await _call(hass, "switch", "turn_off", entity_id)
    mock_api.wifi.set_global_config.assert_awaited_with({"enabled": False})
    assert hass.states.get(entity_id).state == STATE_OFF

    mock_api.wifi.set_global_config.side_effect = HttpRequestError("down")
    with pytest.raises(HomeAssistantError):
        await _call(hass, "switch", "turn_on", entity_id)
    assert hass.states.get(entity_id).state == STATE_OFF


async def test_buttons(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Reboot and mark calls as read."""
    await _call(hass, "button", "press", "button.freebox_delta_reboot")
    mock_api.system.reboot.assert_awaited_once()

    assert hass.states.get("sensor.freebox_delta_missed_calls").state == "1"
    mock_api.call.get_calls_log.return_value = []
    await _call(hass, "button", "press", "button.freebox_delta_mark_calls_as_read")
    mock_api.call.mark_calls_log_as_read.assert_awaited_once()
    assert hass.states.get("sensor.freebox_delta_missed_calls").state == "0"

    mock_api.system.reboot.side_effect = HttpRequestError("down")
    with pytest.raises(HomeAssistantError) as err:
        await _call(hass, "button", "press", "button.freebox_delta_reboot")
    assert err.value.translation_key == "command_failed"


async def test_alarm_without_code(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Without a configured code, every command works without code."""
    entity_id = "alarm_control_panel.alarme"
    assert hass.states.get(entity_id).state == AlarmControlPanelState.DISARMED
    for service, endpoint_id in (
        ("alarm_arm_away", 2),
        ("alarm_arm_home", 3),
        ("alarm_disarm", 4),
        ("alarm_trigger", 1),
    ):
        await _call(hass, ALARM_DOMAIN, service, entity_id)
        mock_api.home.set_home_endpoint_value.assert_awaited_with(
            ALARM_ID, endpoint_id, {"value": None}
        )

    router = init_integration.runtime_data
    _node(mock_api, ALARM_ID)["show_endpoints"][4]["value"] = "alarm1_armed"
    router.home._alarm_detail_at = None  # the alarm detail is due
    await async_poll(hass, init_integration, "home")
    assert hass.states.get(entity_id).state == AlarmControlPanelState.ARMED_AWAY
    _node(mock_api, ALARM_ID)["show_endpoints"][4]["value"] = "unexpected"
    router.home._alarm_detail_at = None
    await async_poll(hass, init_integration, "home")
    assert hass.states.get(entity_id).state == STATE_UNKNOWN


@pytest.mark.parametrize(("code", "code_format"), [("1234", "number"), ("ab", "text")])
async def test_alarm_with_code(
    hass: HomeAssistant, mock_api: MagicMock, code: str, code_format: str
) -> None:
    """A configured code is required to arm and disarm."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=HOST,
        data={CONF_HOST: HOST, CONF_PORT: PORT},
        options={CONF_ALARM_CODE: code},
        minor_version=4,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entity_id = "alarm_control_panel.alarme"
    assert hass.states.get(entity_id).attributes["code_format"] == code_format

    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, ALARM_DOMAIN, "alarm_disarm", entity_id, **{ATTR_CODE: "0"})
    assert err.value.translation_key == "invalid_alarm_code"
    mock_api.home.set_home_endpoint_value.assert_not_awaited()

    await _call(hass, ALARM_DOMAIN, "alarm_disarm", entity_id, **{ATTR_CODE: code})
    mock_api.home.set_home_endpoint_value.assert_awaited_once()
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_alarm_without_endpoints(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """An alarm node without "off" endpoint cannot be disarmed."""
    alarm = _node(mock_api, ALARM_ID)
    mock_api.nodes.append(dict(alarm, id=99, label="Alarme 2", type={}))
    await async_poll(hass, init_integration, "home")
    with pytest.raises(HomeAssistantError) as err:
        await _call(hass, ALARM_DOMAIN, "alarm_disarm", "alarm_control_panel.alarme_2")
    assert err.value.translation_key == "command_not_supported"


async def test_camera(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_api: MagicMock,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """Snapshots over HTTP with the node credentials; the last one is kept."""
    entity_id = "camera.camera"
    assert await async_get_stream_source(hass, entity_id) == (
        "http://freebox:p%40ss%20word@192.168.1.20/img/stream.m3u8"
    )
    url = "http://192.168.1.20/img/snapshot.cgi"
    aioclient_mock.get(url, content=b"jpeg")
    image = await async_get_image(hass, entity_id)
    assert image.content == b"jpeg"
    _method, _url, _data, headers = aioclient_mock.mock_calls[-1]
    assert headers["Authorization"] == "Basic ZnJlZWJveDpwQHNzIHdvcmQ="

    aioclient_mock.clear_requests()
    aioclient_mock.get(url, status=500)
    image = await async_get_image(hass, entity_id)
    assert image.content == b"jpeg"

    _node(mock_api, CAMERA_ID)["props"] = {}
    await async_poll(hass, init_integration, "home")
    assert await async_get_stream_source(hass, entity_id) is None
    with pytest.raises(HomeAssistantError):
        await async_get_image(hass, entity_id)


async def test_device_trackers(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Hosts and the router; new hosts get a tracker."""
    phone = hass.states.get("device_tracker.telephone")
    assert phone.state == STATE_HOME
    assert phone.attributes["last_time_reachable"] == datetime(
        2023, 11, 14, 22, 13, 20, tzinfo=UTC
    )
    assert "last_time_activity" in phone.attributes
    assert hass.states.get("device_tracker.unknown_device").state == STATE_NOT_HOME
    router = hass.states.get("device_tracker.freebox_delta")
    assert router.state == STATE_HOME
    assert router.attributes["connection_type"] == "ftth"
    assert router.attributes["serial"] == "123456789"

    mock_api.lan.get_hosts_list.return_value = [
        *mock_api.lan.get_hosts_list.return_value,
        {"l2ident": {"id": "BB:00:00:00:00:03"}, "primary_name": "TV", "active": True},
    ]
    await async_poll(hass, init_integration, "hosts")
    assert hass.states.get("device_tracker.tv").state == STATE_HOME


async def test_unavailable_when_box_down(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Every entity is unavailable while the box does not answer."""
    mock_api.system.get_config.side_effect = HttpRequestError("down")
    await async_poll(hass, init_integration, "system")
    for entity_id in ("cover.cuisine", "sensor.freebox_delta_download_speed"):
        assert hass.states.get(entity_id).state == STATE_UNAVAILABLE

    mock_api.system.get_config.side_effect = None
    await async_poll(hass, init_integration, "system")
    assert hass.states.get("cover.cuisine").state == STATE_OPEN
