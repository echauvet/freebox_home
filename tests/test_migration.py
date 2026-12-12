"""Tests for the unique ID rewrite of version 1 entries (migration.py)."""

from freebox_home.migration import (
    is_disk_unique_id,
    new_device_identifier,
    new_unique_id,
)
import pytest

MAC = "AA:BB:CC:DD:EE:FF"
TEMPERATURES = {"Température CPU B": "temp_cpub", "Disque dur": "temp_hdd"}


def migrate(domain: str, unique_id: str) -> str | None:
    return new_unique_id(domain, unique_id, MAC, TEMPERATURES)


@pytest.mark.parametrize(
    ("domain", "old", "new"),
    [
        ("sensor", f"{MAC} Freebox download speed {MAC}", f"{MAC} rate_down"),
        ("sensor", f"{MAC} Freebox upload speed {MAC}", f"{MAC} rate_up"),
        ("sensor", f"{MAC} Freebox missed calls {MAC}", f"{MAC} missed"),
        ("sensor", f"{MAC} Freebox Température CPU B {MAC}", f"{MAC} temp_cpub"),
        ("sensor", f"{MAC} Free space 1000 2", f"{MAC} partition_free_space 1000 2"),
        ("sensor", f"{MAC} Battery 12 5", f"{MAC} battery 12 5"),
        ("sensor", f"{MAC} Last action 7 3", f"{MAC} pushed 7 3"),
        ("binary_sensor", f"{MAC} Cover 12 4", f"{MAC} cover 12 4"),
        ("binary_sensor", f"{MAC} Status 13 1", f"{MAC} opening 13 1"),
        ("binary_sensor", f"{MAC} Motion 14 1", f"{MAC} motion 14 1"),
        ("cover", f"{MAC} Shutter 287", f"{MAC} shutter 287"),
        ("cover", f"{MAC} Opener 288", f"{MAC} opener 288"),
        ("switch", f"{MAC} Freebox WiFi", f"{MAC} wifi"),
        ("button", f"{MAC} Reboot Freebox", f"{MAC} reboot"),
        ("button", f"{MAC} Freebox mark calls as read", f"{MAC} mark_calls_as_read"),
    ],
)
def test_rewritten(domain, old, new):
    assert migrate(domain, old) == new


@pytest.mark.parametrize(
    ("domain", "unique_id"),
    [
        # already stable
        ("alarm_control_panel", f"{MAC}-node_3"),
        ("camera", f"{MAC} camera 9"),
        ("device_tracker", "11:22:33:44:55:66"),
        ("switch", f"{MAC} state 20 4"),
        ("sensor", f"{MAC} fan0_speed"),
        ("sensor", f"{MAC} state"),
        ("sensor", f"{MAC} lan_port 1 speed"),
        ("binary_sensor", f"{MAC} raid_degraded 0"),
        ("cover", f"{MAC} basic_shutter 290"),
        # already migrated
        ("sensor", f"{MAC} rate_down"),
        ("sensor", f"{MAC} battery 12 5"),
        # another box
        ("sensor", f"00:11:22:33:44:55 Freebox download speed {MAC}"),
        # a temperature the box no longer reports
        ("sensor", f"{MAC} Freebox Température inconnue {MAC}"),
        # an old name on the wrong platform
        ("switch", f"{MAC} Battery 12 5"),
        ("sensor", f"{MAC} Motion 14 1"),
    ],
)
def test_kept(domain, unique_id):
    assert migrate(domain, unique_id) is None


def test_names_with_spaces_keep_all_ids():
    assert migrate("sensor", f"{MAC} Free space 1000 2") == (
        f"{MAC} partition_free_space 1000 2"
    )


@pytest.mark.parametrize(
    ("identifier", "is_disk", "new"),
    [
        (290, False, f"{MAC}-node_290"),
        ("290", False, f"{MAC}-node_290"),
        (1000, True, f"{MAC}-disk_1000"),
        ("1000", True, f"{MAC}-disk_1000"),
        (0, False, f"{MAC}-node_0"),
        # the router, and identifiers already scoped
        (MAC, False, None),
        (f"{MAC}-node_290", False, None),
        (f"{MAC}-disk_1000", True, None),
    ],
)
def test_device_identifier(identifier, is_disk, new):
    assert new_device_identifier(identifier, MAC, is_disk) == new


def test_disk_unique_id():
    assert is_disk_unique_id(f"{MAC} partition_free_space 1000 2", MAC)
    assert not is_disk_unique_id(f"{MAC} battery 12 5", MAC)
    assert not is_disk_unique_id("00:11:22:33:44:55 partition_free_space 1 2", MAC)
