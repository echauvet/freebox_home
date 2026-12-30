"""Optional API groups: settings, Wi-Fi networks, parental, forwards, line,
downloads, players, phones, Wake-on-LAN and the add_download action.
"""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.freebox_home.api import HttpRequestError
from custom_components.freebox_home.const import DOMAIN
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.components.diagnostics import REDACTED
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er

from .conftest import async_poll
from .const import BSS_ID, HOST_MAC, MAC, PLAYER_ID, PROFILE_ID, REDIR_ID

GROUPS = ("settings", "line", "downloads", "players")


def _eid(hass: HomeAssistant, platform: str, unique_id: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(platform, DOMAIN, unique_id)
    assert entity_id is not None, unique_id
    return entity_id


def _state(hass: HomeAssistant, platform: str, unique_id: str) -> Any:
    return hass.states.get(_eid(hass, platform, unique_id))


async def _call(
    hass: HomeAssistant, domain: str, service: str, entity_id: str, **data: Any
) -> None:
    await hass.services.async_call(
        domain, service, {ATTR_ENTITY_ID: entity_id, **data}, blocking=True
    )


@pytest.fixture
async def enabled(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> MockConfigEntry:
    """Integration with every entity enabled, optional groups polled."""
    registry = er.async_get(hass)
    for entry in er.async_entries_for_config_entry(registry, init_integration.entry_id):
        if entry.disabled_by is not None:
            registry.async_update_entity(entry.entity_id, disabled_by=None)
    await hass.config_entries.async_reload(init_integration.entry_id)
    await hass.async_block_till_done()
    await async_poll(hass, init_integration, *GROUPS)
    return init_integration


async def test_disabled_by_default_sends_nothing(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Only the lists are read, once; nothing is polled while disabled."""
    entity = er.async_get(hass).async_get(_eid(hass, "switch", f"{MAC} dmz"))
    assert entity is not None and entity.disabled_by is not None
    await async_poll(hass, init_integration, *GROUPS)
    mock_api.fw.get_dmz_configuration.assert_not_called()
    mock_api.download.get_download_stats.assert_not_called()
    mock_api.connection.get_ftth.assert_not_called()
    mock_api.player.get_player_status.assert_not_called()
    mock_api.wifi.get_bss.assert_called_once()
    assert not set(GROUPS) & set(init_integration.runtime_data.poll_intervals)


async def test_states(hass: HomeAssistant, enabled: MockConfigEntry) -> None:
    """Every optional entity reads its data."""
    assert set(GROUPS) <= set(enabled.runtime_data.poll_intervals)
    assert _state(hass, "switch", f"{MAC} dmz").state == STATE_OFF
    assert _state(hass, "switch", f"{MAC} upnpigd").state == STATE_ON
    assert _state(hass, "switch", f"{MAC} samba_file_share").state == STATE_ON
    assert _state(hass, "switch", f"{MAC} led_strip").state == STATE_ON
    assert _state(hass, "switch", f"{MAC} bss {BSS_ID}").state == STATE_ON
    profile = _state(hass, "switch", f"{MAC} profile {PROFILE_ID}")
    assert profile.state == STATE_ON
    assert "Enfants" in profile.attributes["friendly_name"]
    redir = _state(hass, "switch", f"{MAC} redir {REDIR_ID}")
    assert redir.state == STATE_ON
    assert "NAS" in redir.attributes["friendly_name"]
    bss = _state(hass, "sensor", f"{MAC} bss_stations {BSS_ID}")
    assert bss.state == "4"
    assert "Maison (5G)" in bss.attributes["friendly_name"]
    assert float(_state(hass, "number", f"{MAC} lcd_brightness").state) == 80
    assert _state(hass, "select", f"{MAC} download_mode").state == "normal"
    assert float(_state(hass, "sensor", f"{MAC} ftth_rx_power").state) == -15.23
    assert _state(hass, "binary_sensor", f"{MAC} ftth_link").state == STATE_ON
    assert float(_state(hass, "sensor", f"{MAC} download_rx_rate").state) == 125
    assert _state(hass, "sensor", f"{MAC} download_nb_tasks_active").state == "2"
    player = _state(hass, "media_player", f"{MAC} player {PLAYER_ID}")
    assert player.state == STATE_ON
    assert player.attributes["volume_level"] == 0.4
    assert player.attributes["is_volume_muted"] is False
    assert player.attributes["media_title"] == "France 2"


async def test_setting_commands(
    hass: HomeAssistant, enabled: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Settings are written, then read back."""
    dmz = _eid(hass, "switch", f"{MAC} dmz")
    await _call(hass, "switch", "turn_on", dmz)
    mock_api.fw.set_dmz_configuration.assert_awaited_with({"enabled": True})
    assert hass.states.get(dmz).state == STATE_ON
    await _call(hass, "switch", "turn_off", dmz)
    assert hass.states.get(dmz).state == STATE_OFF

    brightness = _eid(hass, "number", f"{MAC} lcd_brightness")
    await _call(hass, "number", "set_value", brightness, value=30)
    mock_api.lcd.set_configuration.assert_awaited_with({"brightness": 30})
    assert float(hass.states.get(brightness).state) == 30

    mock_api.fw.set_dmz_configuration.side_effect = HttpRequestError("no ip")
    with pytest.raises(HomeAssistantError):
        await _call(hass, "switch", "turn_on", dmz)
    mock_api.lcd.set_configuration.side_effect = HttpRequestError("refused")
    with pytest.raises(HomeAssistantError):
        await _call(hass, "number", "set_value", brightness, value=10)


async def test_list_commands(
    hass: HomeAssistant, enabled: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Wi-Fi network, parental control and port forward switches."""
    await _call(hass, "switch", "turn_off", _eid(hass, "switch", f"{MAC} bss {BSS_ID}"))
    mock_api.wifi.edit_wifi_bss.assert_awaited_with(
        BSS_ID, {"config": {"enabled": False}}
    )
    parental = _eid(hass, "switch", f"{MAC} profile {PROFILE_ID}")
    # A device added in Freebox OS since the last poll is kept
    mock_api.parental.get_network_controls.return_value[0]["macs"].append("new")
    kept = {"macs": [HOST_MAC, "new"], "cdayranges": []}
    mock_api.parental.get_profiles.reset_mock()
    await _call(hass, "switch", "turn_off", parental)
    mock_api.parental.edit_network_control.assert_awaited_with(
        PROFILE_ID,
        {**kept, "override": True, "override_mode": "denied", "override_until": 0},
    )
    await _call(hass, "switch", "turn_on", parental)
    mock_api.parental.edit_network_control.assert_awaited_with(
        PROFILE_ID, {**kept, "override": False}
    )
    mock_api.parental.get_profiles.assert_not_awaited()  # no new profile
    redir = _eid(hass, "switch", f"{MAC} redir {REDIR_ID}")
    await _call(hass, "switch", "turn_off", redir)
    mock_api.fw.edit_port_forwarding_configuration.assert_awaited_with(
        REDIR_ID, {"enabled": False}
    )
    # An answer that is no list leaves the known forwards alone
    mock_api.fw.get_all_port_forwarding_configuration.return_value = None
    await _call(hass, "switch", "turn_on", redir)
    assert REDIR_ID in enabled.runtime_data.features.redirs


async def test_buttons(
    hass: HomeAssistant, enabled: MockConfigEntry, mock_api: MagicMock
) -> None:
    """WPS, Wake-on-LAN and phone ring."""
    await _call(hass, "button", "press", _eid(hass, "button", f"{MAC} wps {BSS_ID}"))
    mock_api.wifi.start_wps_session.assert_awaited_with({"bssid": BSS_ID})
    await _call(hass, "button", "press", _eid(hass, "button", f"{MAC} wol {HOST_MAC}"))
    mock_api.lan.wake_lan_host.assert_awaited_with({"mac": HOST_MAC, "password": ""})

    with patch("custom_components.freebox_home.box.features.RING_DURATION", 0):
        await _call(hass, "button", "press", _eid(hass, "button", f"{MAC} ring_dect"))
        await _call(hass, "button", "press", _eid(hass, "button", f"{MAC} ring_fxs"))
        # Background tasks, which block_till_done does not wait
        await asyncio.gather(*enabled.runtime_data.features._ring_tasks)
    mock_api.phone.start_dect_page.assert_awaited_once()
    mock_api.phone.stop_dect_page.assert_awaited_once()
    mock_api.phone.stop_fxs_ring.side_effect = HttpRequestError("gone")
    with patch("custom_components.freebox_home.box.features.RING_DURATION", 0):
        await _call(hass, "button", "press", _eid(hass, "button", f"{MAC} ring_fxs"))
        # Background tasks, which block_till_done does not wait
        await asyncio.gather(*enabled.runtime_data.features._ring_tasks)

    # Closed while the phones ring: they are stopped first
    mock_api.phone.stop_dect_page.reset_mock()
    await enabled.runtime_data.features.async_ring(dect=True)
    await hass.config_entries.async_reload(enabled.entry_id)
    mock_api.phone.stop_dect_page.assert_awaited_once()

    # No answer: they may be ringing, unlike after a refusal
    features = enabled.runtime_data.features
    mock_api.phone.stop_dect_page.reset_mock()
    mock_api.phone.start_dect_page.side_effect = HttpRequestError("refused")
    with pytest.raises(HttpRequestError):
        await features.async_ring(dect=True)
    assert not features._ring_tasks
    mock_api.phone.start_dect_page.side_effect = TimeoutError
    with pytest.raises(TimeoutError):
        await features.async_ring(dect=True)
    # Closed while the stop waits for another request: it is still sent
    lock = enabled.runtime_data._api_lock
    await lock.acquire()
    closing = hass.async_create_task(features.async_close())
    await asyncio.sleep(0)
    mock_api.phone.stop_dect_page.assert_not_awaited()
    lock.release()
    await closing
    mock_api.phone.stop_dect_page.assert_awaited_once()

    mock_api.lan.wake_lan_host.side_effect = HttpRequestError("refused")
    with pytest.raises(HomeAssistantError):
        await _call(
            hass, "button", "press", _eid(hass, "button", f"{MAC} wol {HOST_MAC}")
        )


async def test_downloads(
    hass: HomeAssistant, enabled: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Download mode select and the add_download action."""
    mock_api.download.get_download_stats.return_value = {"throttling_mode": "slow"}
    mode = _eid(hass, "select", f"{MAC} download_mode")
    await _call(hass, "select", "select_option", mode, option="slow")
    mock_api.download.set_download_throttling.assert_awaited_with("slow")
    assert hass.states.get(mode).state == "slow"
    mock_api.download.set_download_throttling.side_effect = HttpRequestError("x")
    with pytest.raises(HomeAssistantError):
        await _call(hass, "select", "select_option", mode, option="normal")

    data = {"config_entry_id": enabled.entry_id, "url": "magnet:?xt=1"}
    await hass.services.async_call(DOMAIN, "add_download", data, blocking=True)
    mock_api.download.add_download_task_from_url.assert_awaited_with("magnet:?xt=1")
    mock_api.download.add_download_task_from_url.side_effect = HttpRequestError("x")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(DOMAIN, "add_download", data, blocking=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "add_download",
            {"config_entry_id": "unknown", "url": "x"},
            blocking=True,
        )


async def test_player(
    hass: HomeAssistant, enabled: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Volume, media controls, URL, standby and unreachable player."""
    entity_id = _eid(hass, "media_player", f"{MAC} player {PLAYER_ID}")
    player_api = mock_api.player
    await _call(hass, "media_player", "volume_set", entity_id, volume_level=0.5)
    player_api.update_player_volume.assert_awaited_with(volume=50, player_id=PLAYER_ID)
    await _call(hass, "media_player", "volume_mute", entity_id, is_volume_muted=True)
    player_api.update_player_volume.assert_awaited_with(mute=True, player_id=PLAYER_ID)
    for service, command in (
        ("media_play", "play_pause"),
        ("media_pause", "play_pause"),
        ("media_stop", "stop"),
        ("media_next_track", "next"),
        ("media_previous_track", "prev"),
    ):
        await _call(hass, "media_player", service, entity_id)
        player_api.execute_media_control_command.assert_awaited_with(command, PLAYER_ID)
    await _call(
        hass,
        "media_player",
        "play_media",
        entity_id,
        media_content_type="url",
        media_content_id="tv:?channel=2",
    )
    player_api.open_media_url.assert_awaited_with("tv:?channel=2", PLAYER_ID)

    player_api.execute_media_control_command.side_effect = HttpRequestError("x")
    with pytest.raises(HomeAssistantError):
        await _call(hass, "media_player", "media_play", entity_id)

    # Standby: no volume request
    player_api.get_player_status.return_value = {"power_state": "standby"}
    player_api.get_player_volume.reset_mock()
    await async_poll(hass, enabled, "players")
    assert hass.states.get(entity_id).state == STATE_OFF
    player_api.get_player_volume.assert_not_called()

    player_api.get_player_status.side_effect = HttpRequestError("x")
    await async_poll(hass, enabled, "players")
    assert hass.states.get(entity_id).state == "unknown"

    player_api.get_players.return_value = [{"id": PLAYER_ID, "reachable": False}]
    await async_poll(hass, enabled, "players")
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE

    # Missing from one list, then back
    mock_api.player.get_players.return_value = []
    await async_poll(hass, enabled, "players")
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
    player_api.get_player_status.side_effect = None
    player_api.get_players.return_value = [{"id": PLAYER_ID, "reachable": True}]
    await async_poll(hass, enabled, "players")
    assert hass.states.get(entity_id).state == STATE_OFF


async def test_unsupported_and_errors(
    hass: HomeAssistant, enabled: MockConfigEntry, mock_api: MagicMock
) -> None:
    """A refused setting is unavailable, until the box accepts again."""
    accepted = mock_api.lcd.get_configuration.side_effect
    mock_api.lcd.get_configuration.side_effect = HttpRequestError("unknown")
    await async_poll(hass, enabled, "settings")
    assert "lcd" in enabled.runtime_data.features.unsupported
    state = _state(hass, "number", f"{MAC} lcd_brightness")
    assert state.state == STATE_UNAVAILABLE
    mock_api.lcd.get_configuration.side_effect = accepted
    await async_poll(hass, enabled, "settings")
    state = _state(hass, "number", f"{MAC} lcd_brightness")
    assert state.state != STATE_UNAVAILABLE

    # Refused, then the box restarts: available again although nothing changed
    mock_api.lcd.get_configuration.side_effect = HttpRequestError("busy")
    await async_poll(hass, enabled, "settings")
    mock_api.system.get_config.side_effect = TimeoutError
    await async_poll(hass, enabled, "system")
    mock_api.lcd.get_configuration.side_effect = accepted
    mock_api.system.get_config.side_effect = None
    await async_poll(hass, enabled, "system")
    await async_poll(hass, enabled, "settings")
    assert _state(hass, "number", f"{MAC} lcd_brightness").state == "80.0"

    # A transient error keeps the last values
    mock_api.fw.get_dmz_configuration.side_effect = TimeoutError
    await async_poll(hass, enabled, "settings")
    assert _state(hass, "switch", f"{MAC} dmz").state == STATE_OFF


async def test_xdsl_line(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> None:
    """On xDSL, the xDSL sensors replace the fibre ones."""
    mock_api.connection.get_status.return_value = {"state": "up", "media": "xdsl"}
    mock_api.connection.get_xdsl.return_value = {
        "status": {"status": "showtime"},
        "down": {"attn_10": 125},
    }
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    assert (
        registry.async_get_entity_id("sensor", DOMAIN, f"{MAC} ftth_rx_power") is None
    )
    status_id = _eid(hass, "sensor", f"{MAC} xdsl_status")
    registry.async_update_entity(status_id, disabled_by=None)
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    await async_poll(hass, config_entry, "line")
    assert hass.states.get(status_id).state == "showtime"


async def test_diagnostics_and_unload(
    hass: HomeAssistant, enabled: MockConfigEntry
) -> None:
    """Diagnostics summarise the groups; secrets are redacted."""
    from custom_components.freebox_home.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    data = await async_get_config_entry_diagnostics(hass, enabled)
    features = data["router"]["features"]
    assert features["players"] == 1
    assert features["settings"]["ftp"]["password"] == REDACTED
    assert set(features["watched_groups"]) == set(GROUPS)
    assert await hass.config_entries.async_unload(enabled.entry_id)
    assert enabled.state is ConfigEntryState.NOT_LOADED


async def test_refusals_are_retried(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """A key that worked is asked again; another one after an outage."""
    features = init_integration.runtime_data.features
    features.watch("dmz")
    features.watch("lte")
    refused = AsyncMock(side_effect=HttpRequestError("busy"))

    await features._call("dmz", AsyncMock(return_value={}))
    await features._call("dmz", refused)
    await features._call("lte", refused)
    assert {"dmz", "lte"} <= features.unsupported
    assert features.watched("dmz")
    assert not features.watched("lte")

    await features._call("dmz", AsyncMock(return_value={}))
    assert "dmz" not in features.unsupported
    features.retry_unsupported()
    assert features.watched("lte")
