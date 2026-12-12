"""Identifiers of older entries, rewritten to stable keys.

Pure logic (no Home Assistant), unit tested in ``tests/``.

Unique IDs (:func:`new_unique_id`). Before 2.0, most
unique IDs embedded the English display name of the entity (``"<mac> Freebox
download speed <mac>"``): renaming an entity would have recreated it. They now
embed the entity key instead (``"<mac> rate_down"``). The entity registry
keeps the entity_id, history and customisations across the rewrite.

Unique IDs already built from stable data are kept: alarm, camera, device
trackers (MAC address), home node switches (endpoint name from the box), fans,
LAN ports, RAID arrays and the connection state, addresses and bandwidth.

Device identifiers (:func:`new_device_identifier`). Home nodes and disks were
identified by their bare id (``290``, ``1000``): a node and a disk with the same
id, or the same node id on two boxes, shared one device. They now embed the
router MAC and the kind of device (``"<mac>-node_290"``, ``"<mac>-disk_1000"``).
"""

from __future__ import annotations

from collections.abc import Mapping
import re

# Whole unique ID (after the router MAC), by platform domain
_FIXED: dict[str, dict[str, str]] = {
    "sensor": {
        "Freebox download speed {mac}": "rate_down",
        "Freebox upload speed {mac}": "rate_up",
        "Freebox missed calls {mac}": "missed",
    },
    "switch": {"Freebox WiFi": "wifi"},
    "button": {
        "Reboot Freebox": "reboot",
        "Freebox mark calls as read": "mark_calls_as_read",
    },
}

# Old display name followed by numeric ids (disk/partition, node/endpoint)
_NAMED: dict[str, dict[str, str]] = {
    "sensor": {
        "Free space": "partition_free_space",
        "Battery": "battery",
        "Last action": "pushed",
    },
    "binary_sensor": {"Cover": "cover", "Status": "opening", "Motion": "motion"},
    "cover": {"Shutter": "shutter", "Opener": "opener"},
}
_IDS = re.compile(r"^(?P<name>.+?) (?P<ids>-?\d+(?: -?\d+)*)$")
_BARE_ID = re.compile(r"^-?\d+$")

# Description key of the disk partition sensors: an entity whose unique ID
# starts with "<mac> <key> " belongs to a disk device
DISK_SENSOR_KEY = "partition_free_space"


def node_device_identifier(mac: str, node_id: object) -> str:
    """Device registry identifier of a home node of the box ``mac``."""
    return f"{mac}-node_{node_id}"


def disk_device_identifier(mac: str, disk_id: object) -> str:
    """Device registry identifier of a disk of the box ``mac``."""
    return f"{mac}-disk_{disk_id}"


def is_disk_unique_id(unique_id: str, mac: str) -> bool:
    """True for the unique ID of a disk partition sensor of the box ``mac``."""
    return unique_id.startswith(f"{mac} {DISK_SENSOR_KEY} ")


def new_device_identifier(identifier: object, mac: str, is_disk: bool) -> str | None:
    """Scoped identifier replacing a bare node or disk id, or None to keep it.

    ``identifier`` is the second item of a device identifier of the domain, a
    number or its text. The router (its MAC) and identifiers already scoped
    are kept.
    """
    text = str(identifier)
    if not _BARE_ID.match(text):
        return None
    if is_disk:
        return disk_device_identifier(mac, text)
    return node_device_identifier(mac, text)


def new_unique_id(
    domain: str,
    unique_id: str,
    mac: str,
    temperature_ids: Mapping[str, str],
) -> str | None:
    """Stable unique ID replacing a version 1 one, or None to keep it.

    ``temperature_ids`` maps the name of each temperature sensor reported by
    the box to its id: version 1 keyed temperatures by name.
    """
    prefix = f"{mac} "
    if not unique_id.startswith(prefix):
        return None
    rest = unique_id[len(prefix) :]

    if (key := _FIXED.get(domain, {}).get(rest.replace(mac, "{mac}"))) is not None:
        return f"{mac} {key}"

    if domain == "sensor" and rest.startswith("Freebox ") and rest.endswith(f" {mac}"):
        name = rest[len("Freebox ") : -len(f" {mac}")]
        if (temperature_id := temperature_ids.get(name)) is not None:
            return f"{mac} {temperature_id}"

    if (match := _IDS.match(rest)) is not None:
        key = _NAMED.get(domain, {}).get(match["name"])
        if key is not None:
            return f"{mac} {key} {match['ids']}"
    return None
