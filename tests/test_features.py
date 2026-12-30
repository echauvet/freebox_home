"""Readers of the optional API groups (logic/features.py)."""

from freebox_home.logic.features import (
    GROUP_DOWNLOADS,
    GROUP_LINE,
    GROUP_PLAYERS,
    GROUP_SETTINGS,
    bss_enabled,
    bss_label,
    bss_station_count,
    feature_group,
    ftth_values,
    parental_allowed,
    parental_payload,
    player_key,
    player_label,
    player_media_title,
    player_power,
    redir_label,
    scaled,
    setting_flag,
    volume_level,
    xdsl_values,
)
import pytest


@pytest.mark.parametrize(
    ("key", "group"),
    [
        ("dmz", GROUP_SETTINGS),
        ("bss", GROUP_SETTINGS),
        ("line", GROUP_LINE),
        ("downloads", GROUP_DOWNLOADS),
        (player_key(3), GROUP_PLAYERS),
        ("nope", None),
    ],
)
def test_feature_group(key, group):
    assert feature_group(key) == group


def test_scaled():
    assert scaled(-1523, 100) == -15.23
    assert scaled(True, 1) is None
    assert scaled("12", 1) is None


def test_xdsl_values():
    values = xdsl_values(
        {
            "status": {"status": "showtime"},
            "down": {"attn_10": 125, "snr": 6, "maxrate": 20000},
            "up": {"attn": 7, "snr_10": 61},
        }
    )
    assert values["xdsl_status"] == "showtime"
    assert values["xdsl_down_attn"] == 12.5
    assert values["xdsl_down_snr"] == 6
    assert values["xdsl_down_maxrate"] == 20000
    assert values["xdsl_up_attn"] == 7
    assert values["xdsl_up_snr"] == 6.1
    assert values["xdsl_up_maxrate"] is None
    assert (
        xdsl_values({"status": {"status": "weird"}, "down": []})["xdsl_status"] is None
    )
    assert xdsl_values(None) == {}


def test_ftth_values():
    assert ftth_values({"sfp_pwr_rx": -1523, "sfp_pwr_tx": 256, "link": True}) == {
        "ftth_rx_power": -15.23,
        "ftth_tx_power": 2.56,
        "ftth_link": True,
    }
    no_report = ftth_values({"sfp_has_power_report": False, "sfp_pwr_rx": 1})
    assert no_report == {
        "ftth_rx_power": None,
        "ftth_tx_power": None,
        "ftth_link": None,
    }
    assert ftth_values("x") == {}


def test_setting_flag():
    assert setting_flag({"enabled": True}, "enabled") is True
    assert setting_flag({"enabled": 1}, "enabled") is None
    assert setting_flag(None, "enabled") is None


def test_bss():
    bss = {
        "id": "aa",
        "phy_id": 1,
        "use_shared_params": True,
        "shared_bss_params": {"ssid": "Maison"},
        "bss_params": {"enabled": False, "ssid": "Other"},
        "status": {"state": "active", "sta_count": 3},
    }
    assert bss_label(bss, {1: "5G"}) == "Maison (5G)"
    assert bss_label({"id": "aa"}, {}) == "aa"
    assert bss_enabled(bss) is False
    assert bss_enabled({"status": {"state": "active"}}) is True
    assert bss_enabled({"status": {}}) is None
    assert bss_enabled(None) is None
    assert bss_station_count(bss) == 3
    assert bss_station_count({"status": {"sta_count": True}}) is None


def test_parental():
    assert parental_allowed({"current_mode": "webonly"}) is True
    assert parental_allowed({"current_mode": "denied"}) is False
    assert parental_allowed(None) is None
    denied = {"override": True, "override_mode": "denied", "override_until": 0}
    assert parental_payload({}, False) == denied
    rule = {"rule_mode": "allowed", "macs": ["m"], "cdayranges": [], "hosts": ["h"]}
    kept = {"macs": ["m"], "cdayranges": []}
    assert parental_payload(rule, False) == {**kept, **denied}
    assert parental_payload(rule, True) == {**kept, "override": False}
    assert parental_payload({"rule_mode": "denied"}, True) == {
        "override": True,
        "override_mode": "allowed",
        "override_until": 0,
    }


def test_redir_label():
    assert redir_label({"comment": "NAS"}) == "NAS"
    assert (
        redir_label({"ip_proto": "tcp", "wan_port_start": 80, "wan_port_end": 80})
        == "TCP 80"
    )
    assert (
        redir_label({"ip_proto": "udp", "wan_port_start": 10, "wan_port_end": 20})
        == "UDP 10-20"
    )


def test_players():
    assert player_label({"id": 2}) == "Freebox Player 2"
    assert player_label({"device_name": "Salon"}) == "Salon"
    assert player_power({"power_state": "running"}) is True
    assert player_power({"power_state": "standby"}) is False
    assert player_power(None) is None
    status = {"foreground_app": {"context": {"channel": {"channelName": "Arte"}}}}
    assert player_media_title(status) == "Arte"
    assert player_media_title({}) is None
    assert volume_level({"volume": 40}) == 0.4
    assert volume_level({"volume": 140}) == 1.0
    assert volume_level(None) is None
