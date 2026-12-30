"""Home automation: nodes, alarm, permission, fast refresh, io-homecontrol."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from custom_components.freebox_home.api import HttpRequestError
from custom_components.freebox_home.const import DOMAIN
from custom_components.freebox_home.logic.nodes import Reaction, node_signature
from custom_components.freebox_home.logic.polling import (
    ALARM_STATE_INTERVAL,
    HOME_FAILURES_UNAVAILABLE,
    HOME_INTERVAL_ALARM,
    HOME_INTERVAL_IDLE,
    HOME_VALUE_EVENT,
    PERMISSIONS_RECHECK_INTERVAL,
)
from custom_components.freebox_home.logic.pubsub import node_topic
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from homeassistant.components.alarm_control_panel import AlarmControlPanelState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from .conftest import async_poll
from .const import (
    ALARM_ID,
    BASIC_SHUTTER_ID,
    DWS_ID,
    MAC,
    OPENER_ID,
    PIR_ID,
    SHUTTER_ID,
    SYSTEM_CONFIG,
)


def _node(api: MagicMock, node_id: int) -> dict[str, Any]:
    return next(node for node in api.nodes if node["id"] == node_id)


def uptime_known(router: Any) -> bool:
    """The box uptime is read from the system data (3600 s in the fixture)."""
    return router.uptime is not None and router.uptime >= 3600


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
    # The answer given when the session was opened would never change
    mock_api.get_permissions.assert_awaited_once_with(refresh=True)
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


async def test_alarm_state_spared(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """The alarm state is read once a minute, or when a sensor changes."""
    router = init_integration.runtime_data
    read = mock_api.home.get_home_endpoint_value
    alarm = "alarm_control_panel.alarme"
    read.reset_mock()
    # The list says "armed": not trusted for the alarm state.
    _node(mock_api, ALARM_ID)["show_endpoints"][4]["value"] = "alarm1_armed"
    await async_poll(hass, init_integration, "home")
    read.assert_not_awaited()
    assert hass.states.get(alarm).state == AlarmControlPanelState.DISARMED

    # A sensor of the alarm changes: its state is read at once.
    _node(mock_api, PIR_ID)["show_endpoints"][0]["value"] = False
    await async_poll(hass, init_integration, "home")
    read.assert_awaited_once_with(ALARM_ID, 5)
    assert hass.states.get(alarm).state == AlarmControlPanelState.ARMED_AWAY

    # A minute later, without any change: read again.
    read.reset_mock()
    router.home._alarm_read_at -= ALARM_STATE_INTERVAL
    await async_poll(hass, init_integration, "home")
    read.assert_awaited_once_with(ALARM_ID, 5)
    mock_api.home.get_home_node.assert_not_awaited()  # its detail is not needed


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

    mock_api.nodes.clear()  # an empty list: every node is gone
    await async_poll(hass, init_integration, "home")
    assert hass.states.get("binary_sensor.detecteur").state == STATE_UNAVAILABLE


async def test_pushed_outside_move_followed(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A pushed move is followed too: the list is then read every 5 min only."""
    router = init_integration.runtime_data
    router.events.connected = True
    signal = _node(mock_api, SHUTTER_ID)["show_endpoints"][0]
    signal["value"] = 60
    router._on_home_event(HOME_VALUE_EVENT, {"node_id": SHUTTER_ID, "value": 60})
    await hass.async_block_till_done()
    assert router.home.fast_refresh_node_ids == [SHUTTER_ID]
    assert hass.states.get("cover.cuisine").state == "closing"

    # The next event does not restart it
    task = router.home._fast_refresh_tasks[SHUTTER_ID]
    signal["value"] = 80
    router._on_home_event(HOME_VALUE_EVENT, {"node_id": SHUTTER_ID, "value": 80})
    await hass.async_block_till_done()
    assert router.home._fast_refresh_tasks[SHUTTER_ID] is task
    assert hass.states.get("cover.cuisine").state == "closing"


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
    # A minute later: a real travel, not an echo of the target
    later = time.monotonic() + 60
    with patch("custom_components.freebox_home.cover.time.monotonic", lambda: later):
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


async def test_outside_move_followed(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A cover moved by a remote is followed, once, unless already at an end."""
    home = init_integration.runtime_data.home
    signal = _node(mock_api, SHUTTER_ID)["show_endpoints"][0]

    signal["value"] = 100  # travel already over
    await async_poll(hass, init_integration, "home")
    assert home.fast_refresh_node_ids == []
    assert hass.states.get("cover.cuisine").state == "closed"

    signal["value"] = 80
    later = time.monotonic() + 60
    with patch("custom_components.freebox_home.cover.time.monotonic", lambda: later):
        await async_poll(hass, init_integration, "home")
    assert home.fast_refresh_node_ids == [SHUTTER_ID]
    assert hass.states.get("cover.cuisine").state == "opening"
    home.stop_fast_refresh(SHUTTER_ID)

    # The detail is ahead of the list, which stays late: no refresh loop
    home.nodes[SHUTTER_ID]["show_endpoints"][0]["value"] = 50
    init_integration.runtime_data.signals.publish(node_topic(SHUTTER_ID))
    await async_poll(hass, init_integration, "home")
    assert home.fast_refresh_node_ids == []
    assert hass.states.get("cover.cuisine").state == "open"


async def test_io_homecontrol_hang_reported(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Two io moves without reaction: an issue, but no reboot unless enabled."""
    router = init_integration.runtime_data
    issue_id = f"io_homecontrol_{init_integration.entry_id}"
    issues = ir.async_get(hass)
    await router.home._record_io_command(SHUTTER_ID, False)
    assert issues.async_get_issue(DOMAIN, issue_id) is None
    await router.home._record_io_command(OPENER_ID, False)
    issue = issues.async_get_issue(DOMAIN, issue_id)
    assert issue.translation_key == "io_homecontrol_unresponsive"
    mock_api.system.reboot.assert_not_awaited()
    # A device reacts again: the issue goes away.
    await router.home._record_io_command(SHUTTER_ID, True)
    assert issues.async_get_issue(DOMAIN, issue_id) is None


async def test_false_position_reported(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A position never reached raises an alert, no reboot, until a real move."""
    router = init_integration.runtime_data
    router.options = replace(router.options, auto_reboot=True, temp_refresh_duration=0)
    router._uptime = (48 * 3600, time.monotonic())
    issues = ir.async_get(hass)
    issue_id = f"io_false_position_{init_integration.entry_id}"
    clock = [time.monotonic()]
    signal = _node(mock_api, SHUTTER_ID)["show_endpoints"][0]

    async def close(reported: int, after: float) -> None:
        await hass.services.async_call(
            "cover", "close_cover", {"entity_id": "cover.cuisine"}, blocking=True
        )
        clock[0] += after
        signal["value"] = reported
        task = router.home._fast_refresh_tasks[SHUTTER_ID]
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=3))
        await task

    with patch("custom_components.freebox_home.cover.time.monotonic", lambda: clock[0]):
        await close(0, after=1)
        await close(60, after=1)
        issue = issues.async_get_issue(DOMAIN, issue_id)
        assert issue.translation_key == "io_homecontrol_false_position"
        assert issue.translation_placeholders["device"] == "Cuisine"
        assert issue.translation_placeholders["position"] == "40"
        mock_api.system.reboot.assert_not_awaited()
        assert not router.home.io_health.hung(time.monotonic())

        await close(100, after=30)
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
    await router.home._record_io_command(OPENER_ID, False)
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
    await router.home._record_io_command(OPENER_ID, False)
    assert "Automatic reboot of Freebox" in caplog.text
    issues = ir.async_get(hass)
    issue_id = f"io_homecontrol_{init_integration.entry_id}"
    issue = issues.async_get_issue(DOMAIN, issue_id)
    assert issue.translation_key == "io_homecontrol_unresponsive"

    # No answer: it is probably rebooting
    mock_api.system.reboot.side_effect = TimeoutError
    await router.home._record_io_command(SHUTTER_ID, False)
    await router.home._record_io_command(OPENER_ID, False)
    issue = issues.async_get_issue(DOMAIN, issue_id)
    assert issue.translation_key == "io_homecontrol_rebooted"


async def test_alarm_code_not_logged(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Users attach their debug log to issues: no secret in it."""
    router = init_integration.runtime_data
    router.options = replace(router.options, temp_refresh_duration=0)
    with patch("custom_components.freebox_home.box.home.asyncio.sleep", AsyncMock()):
        await router.home._fast_refresh_loop(ALARM_ID, True, None, ())
    assert "'state': 'idle'" in caplog.text
    assert "9876" not in caplog.text


@pytest.mark.parametrize(
    ("node_id", "reaction", "recorded"),
    [
        (
            SHUTTER_ID,
            lambda: Reaction.IGNORED,
            [False],
        ),  # io, asked to move, never moved
        (SHUTTER_ID, lambda: Reaction.MOVED, [True]),  # io, moved
        (SHUTTER_ID, lambda: None, []),  # cannot be told
        (SHUTTER_ID, None, []),  # a stop, or no command
        (BASIC_SHUTTER_ID, lambda: Reaction.IGNORED, []),  # not io-homecontrol
    ],
)
async def test_fast_refresh_records_io_reactions(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_api: MagicMock,
    node_id: int,
    reaction: Callable[[], Reaction | None] | None,
    recorded: list[bool],
) -> None:
    """Only a move asked of an io device tells about its radio stack."""
    router = init_integration.runtime_data
    router.options = replace(router.options, temp_refresh_duration=0)
    record = AsyncMock()

    async def _sleep(_delay: float) -> None:
        """No wait."""

    with (
        patch.object(router.home, "_record_io_command", record),
        patch("custom_components.freebox_home.box.home.asyncio.sleep", _sleep),
    ):
        await router.home._fast_refresh_loop(
            node_id,
            True,
            None,
            node_signature(router.home.nodes[node_id]),
            reaction,
        )
    assert [call.args[1] for call in record.await_args_list] == recorded
    assert uptime_known(router)


async def test_home_failures_make_nodes_unavailable(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_api: MagicMock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failing home API does not freeze its sensors; logged once."""
    sensor = "binary_sensor.porte"
    state = hass.states.get(sensor).state
    nodes = mock_api.home.get_home_nodes.side_effect
    mock_api.home.get_home_nodes.side_effect = HttpRequestError("internal")
    for _ in range(HOME_FAILURES_UNAVAILABLE - 1):
        await async_poll(hass, init_integration, "home")
    assert hass.states.get(sensor).state == state
    await async_poll(hass, init_integration, "home")
    assert hass.states.get(sensor).state == STATE_UNAVAILABLE
    warnings = [r for r in caplog.records if "fetching home nodes" in r.message]
    assert [r.levelname for r in warnings].count("WARNING") == 1

    mock_api.home.get_home_nodes.side_effect = nodes
    await async_poll(hass, init_integration, "home")
    assert hass.states.get(sensor).state == state


async def test_silent_box_is_no_io_failure(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Without an answer about the node, nothing is said of io-homecontrol."""
    router = init_integration.runtime_data
    router.options = replace(router.options, temp_refresh_duration=0)
    mock_api.home.get_home_endpoint_value.side_effect = TimeoutError
    record = AsyncMock()
    with (
        patch.object(router.home, "_record_io_command", record),
        patch("custom_components.freebox_home.box.home.asyncio.sleep", AsyncMock()),
    ):
        await router.home._fast_refresh_loop(
            SHUTTER_ID, True, None, (), lambda: Reaction.IGNORED
        )
    record.assert_not_awaited()


async def test_alarm_state_read_directly(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_api: MagicMock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A box that leaves the state out of the node is asked for it directly."""
    home = init_integration.runtime_data.home
    alarm = "alarm_control_panel.alarme"
    node = _node(mock_api, ALARM_ID)
    node["show_endpoints"] = [e for e in node["show_endpoints"] if e["id"] != 5]
    read = mock_api.home.get_home_endpoint_value
    read.side_effect = None

    home.nodes.pop(ALARM_ID)  # as at startup: never seen with its state
    read.return_value = {"value": "alarm2_armed"}
    home._alarm_read_at = None
    await async_poll(hass, init_integration, "home")
    read.assert_awaited_with(ALARM_ID, 5)
    assert hass.states.get(alarm).state == AlarmControlPanelState.ARMED_HOME

    # A state never seen before, or a refusal: unknown, and logged once
    read.return_value = {"value": "brand_new"}
    await home.async_refresh_node(ALARM_ID)
    await home.async_refresh_node(ALARM_ID)
    assert hass.states.get(alarm).state == STATE_UNKNOWN
    assert caplog.text.count("Unknown state of the alarm Alarme: 'brand_new'") == 1
    read.side_effect = HttpRequestError("nope")
    await home.async_refresh_node(ALARM_ID)
    await home.async_refresh_node(ALARM_ID)
    assert caplog.text.count("refuses to read endpoint 5") == 1
    # Refused, but the node detail holds it
    node["show_endpoints"].append(
        {"id": 5, "name": "state", "ep_type": "signal", "value": "alarm1_armed"}
    )
    await home.async_refresh_node(ALARM_ID)
    assert hass.states.get(alarm).state == AlarmControlPanelState.ARMED_AWAY

    # No such endpoint: nothing to read directly
    node["type"]["endpoints"] = []
    await async_poll(hass, init_integration, "home")
    read.reset_mock()
    await home.async_refresh_node(ALARM_ID)
    read.assert_not_awaited()


async def test_alarm_failures(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_api: MagicMock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An alarm that cannot be read does not keep its last state for ever."""
    home = init_integration.runtime_data.home
    alarm = "alarm_control_panel.alarme"
    read = mock_api.home.get_home_endpoint_value.side_effect
    mock_api.home.get_home_endpoint_value.side_effect = aiohttp.ClientError
    for _ in range(HOME_FAILURES_UNAVAILABLE):
        assert hass.states.get(alarm).state == AlarmControlPanelState.DISARMED
        home._alarm_read_at = None
        await async_poll(hass, init_integration, "home")
    assert hass.states.get(alarm).state == STATE_UNAVAILABLE
    warnings = [r for r in caplog.records if "reading the alarm" in r.message]
    assert [r.levelname for r in warnings].count("WARNING") == 1

    mock_api.home.get_home_endpoint_value.side_effect = read
    home._alarm_read_at = None
    await async_poll(hass, init_integration, "home")
    assert hass.states.get(alarm).state == AlarmControlPanelState.DISARMED


async def _update_entity(hass: HomeAssistant, entity_id: str) -> None:
    await async_setup_component(hass, "homeassistant", {})
    await hass.services.async_call(
        "homeassistant", "update_entity", {"entity_id": entity_id}, blocking=True
    )


async def test_read_on_demand(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Covers are read directly when asked, and only then; others by their node."""
    read = mock_api.home.get_home_endpoint_value
    read.side_effect = None
    read.return_value = {"value": 100}
    read.reset_mock()
    await async_poll(hass, init_integration, "home")
    read.assert_not_awaited()

    await _update_entity(hass, "cover.cuisine")
    read.assert_awaited_once_with(SHUTTER_ID, 1)
    assert hass.states.get("cover.cuisine").state == "closed"
    # The list keeps its old position, and does not bring it back
    await async_poll(hass, init_integration, "home")
    assert hass.states.get("cover.cuisine").state == "closed"
    # The list moves again: it is right
    _node(mock_api, SHUTTER_ID)["show_endpoints"][0]["value"] = 0
    await async_poll(hass, init_integration, "home")
    assert hass.states.get("cover.cuisine").attributes["current_position"] == 100

    mock_api.home.get_home_node.reset_mock()
    await _update_entity(hass, "binary_sensor.porte")
    mock_api.home.get_home_node.assert_awaited_once_with(DWS_ID)

    # Nothing is asked of a box that is down
    init_integration.runtime_data.home.present_node_ids = set()
    read.reset_mock()
    await _update_entity(hass, "cover.cuisine")
    read.assert_not_awaited()


async def test_direct_read_refused(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """The node detail is read instead; without any answer, nothing changes."""
    read = mock_api.home.get_home_endpoint_value
    read.side_effect = HttpRequestError("nope")
    mock_api.home.get_home_node.reset_mock()
    await _update_entity(hass, "cover.cuisine")
    mock_api.home.get_home_node.assert_awaited_once_with(SHUTTER_ID)

    read.side_effect = TimeoutError
    position = hass.states.get("cover.cuisine").attributes["current_position"]
    await _update_entity(hass, "cover.cuisine")
    state = hass.states.get("cover.cuisine")
    assert state.attributes["current_position"] == position


async def test_polled_faster_once_armed(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Sensors are read every minute while disarmed, and at once when arming."""
    router = init_integration.runtime_data
    assert router.poll_intervals["home"] == HOME_INTERVAL_IDLE
    _node(mock_api, ALARM_ID)["show_endpoints"][4]["value"] = "alarm1_arming"
    mock_api.home.get_home_nodes.reset_mock()
    await router.home.async_refresh_node(ALARM_ID)
    assert router.poll_intervals["home"] == HOME_INTERVAL_ALARM
    await async_poll(hass, init_integration)
    mock_api.home.get_home_nodes.assert_awaited_once()


async def test_cover_endpoint_gone(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A cover listed without its position is not given an old one."""
    _node(mock_api, SHUTTER_ID)["show_endpoints"] = []
    init_integration.runtime_data.home._listed_positions[SHUTTER_ID] = None
    await async_poll(hass, init_integration, "home")
    assert hass.states.get("cover.cuisine").state == STATE_UNKNOWN
