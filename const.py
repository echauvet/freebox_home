"""Constants, enumerations and entity descriptions for the Freebox Home integration.

Option keys, bounds and defaults live in :mod:`.validation`, which is kept free
of Home Assistant imports so it can be unit tested.
"""

from __future__ import annotations

import enum
import socket

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntityDescription,
)
from homeassistant.components.cover import CoverDeviceClass, CoverEntityDescription
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    Platform,
    UnitOfDataRate,
)
from homeassistant.helpers.entity import EntityCategory

from .utilities import CONNECTION_STATES

DOMAIN = "freebox_home"
SERVICE_REBOOT = "reboot"

# Fast polling started after a command stops once the device state has changed,
# then stayed the same for this many seconds.
FAST_REFRESH_NO_CHANGE_TIMEOUT = 20

# The application token grants API access with every permission the user
# granted on the box: keep it readable by the owner only.
TOKEN_FILE_MODE = 0o600
TOKEN_DIR_MODE = 0o700

# The token saved on the box is bound to ``app_id``: changing it invalidates
# every saved token. The core ``freebox`` integration uses the same id.
APP_DESC = {
    "app_id": "hass",
    "app_name": "Home Assistant",
    "app_version": "0.109",
    "device_name": socket.gethostname(),
}
API_VERSION = "v6"

PLATFORMS = [
    Platform.ALARM_CONTROL_PANEL,
    Platform.DEVICE_TRACKER,
    Platform.SENSOR,
    Platform.BUTTON,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.COVER,
    Platform.CAMERA,
]


class FreeboxHomeCategory(enum.StrEnum):
    """Freebox Home node categories handled by the integration."""

    ALARM = "alarm"
    CAMERA = "camera"
    DWS = "dws"
    IOHOME = "iohome"
    KFB = "kfb"
    OPENER = "opener"
    PIR = "pir"
    RTS = "rts"


DEFAULT_DEVICE_NAME = "Unknown device"

# Storage folder (under .storage/) holding the application token files
STORAGE_KEY = DOMAIN
STORAGE_VERSION = 1

# Router sensors. Here and below, unless stated otherwise, the description
# *name* is part of the unique_id: never rename it.
CONNECTION_SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="rate_down",
        name="Freebox download speed",
        native_unit_of_measurement=UnitOfDataRate.KILOBYTES_PER_SECOND,
        icon="mdi:download-network",
    ),
    SensorEntityDescription(
        key="rate_up",
        name="Freebox upload speed",
        native_unit_of_measurement=UnitOfDataRate.KILOBYTES_PER_SECOND,
        icon="mdi:upload-network",
    ),
)
# Connection state, addresses and line bandwidth. Unlike the rate sensors
# above, their unique_id is built from the *key*.
CONNECTION_INFO_SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="state",
        name="Freebox connection state",
        device_class=SensorDeviceClass.ENUM,
        options=list(CONNECTION_STATES),
        icon="mdi:wan",
    ),
    SensorEntityDescription(
        key="ipv4",
        name="Freebox IPv4 address",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:ip-network",
    ),
    SensorEntityDescription(
        key="ipv6",
        name="Freebox IPv6 address",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:ip-network",
    ),
    SensorEntityDescription(
        key="bandwidth_down",
        name="Freebox download bandwidth",
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.BITS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="bandwidth_up",
        name="Freebox upload bandwidth",
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.BITS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)
CONNECTION_SENSORS_KEYS: list[str] = [
    desc.key for desc in (*CONNECTION_SENSORS, *CONNECTION_INFO_SENSORS)
]
FAN_SENSOR = SensorEntityDescription(
    key="fan",
    native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
    state_class=SensorStateClass.MEASUREMENT,
    entity_category=EntityCategory.DIAGNOSTIC,
    icon="mdi:fan",
)
CALL_SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="missed",
        name="Freebox missed calls",
        icon="mdi:phone-missed",
    ),
)
DISK_PARTITION_SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="partition_free_space",
        name="Free space",
        native_unit_of_measurement=PERCENTAGE,
        icon="mdi:harddisk",
    ),
)

# LAN switch ports and RAID arrays (unique_id built from the key). Traffic
# needs one request per port: disabled by default.
LAN_PORT_SPEED_SENSOR = SensorEntityDescription(
    key="speed",
    name="speed",
    device_class=SensorDeviceClass.DATA_RATE,
    native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
    entity_category=EntityCategory.DIAGNOSTIC,
)
LAN_PORT_TRAFFIC_SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="rx_bytes_rate",
        name="received",
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.BYTES_PER_SECOND,
        suggested_unit_of_measurement=UnitOfDataRate.KILOBYTES_PER_SECOND,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="tx_bytes_rate",
        name="sent",
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.BYTES_PER_SECOND,
        suggested_unit_of_measurement=UnitOfDataRate.KILOBYTES_PER_SECOND,
        entity_registry_enabled_default=False,
    ),
)
LAN_PORT_LINK_SENSOR = BinarySensorEntityDescription(
    key="link",
    name="link",
    device_class=BinarySensorDeviceClass.CONNECTIVITY,
    entity_category=EntityCategory.DIAGNOSTIC,
)
RAID_DEGRADED_SENSOR = BinarySensorEntityDescription(
    key="raid_degraded",
    name="degraded",
    device_class=BinarySensorDeviceClass.PROBLEM,
    entity_category=EntityCategory.DIAGNOSTIC,
)

# Home node sensors, keyed by endpoint name
HOME_NODES_SENSORS: dict[str, SensorEntityDescription] = {
    "battery": SensorEntityDescription(
        key="battery",
        name="Battery",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
    ),
    "pushed": SensorEntityDescription(key="pushed", name="Last action"),
}

# Home node binary sensors (description name in the unique_id)
HOME_NODES_BINARY_SENSORS: dict[str, BinarySensorEntityDescription] = {
    "cover": BinarySensorEntityDescription(
        key="cover",
        name="Cover",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=BinarySensorDeviceClass.OPENING,
    ),
    "opening": BinarySensorEntityDescription(
        key="opening",
        name="Status",
        device_class=BinarySensorDeviceClass.OPENING,
    ),
    "motion": BinarySensorEntityDescription(
        key="motion",
        name="Motion",
        device_class=BinarySensorDeviceClass.MOTION,
    ),
}

# Covers, keyed by node category (description name in the unique_id)
HOME_NODES_COVERS: dict[str, CoverEntityDescription] = {
    "shutter": CoverEntityDescription(
        key="shutter", name="Shutter", device_class=CoverDeviceClass.SHUTTER
    ),
    "opener": CoverEntityDescription(
        key="opener", name="Opener", device_class=CoverDeviceClass.WINDOW
    ),
    "basic_shutter": CoverEntityDescription(
        key="basic_shutter",
        name="basic_shutter",
        device_class=CoverDeviceClass.SHUTTER,
    ),
}

DEVICE_ICONS = {
    "freebox_delta": "mdi:television-guide",
    "freebox_hd": "mdi:television-guide",
    "freebox_mini": "mdi:television-guide",
    "freebox_player": "mdi:television-guide",
    "ip_camera": "mdi:cctv",
    "ip_phone": "mdi:phone-voip",
    "laptop": "mdi:laptop",
    "multimedia_device": "mdi:play-network",
    "nas": "mdi:nas",
    "networking_device": "mdi:network",
    "printer": "mdi:printer",
    "router": "mdi:router-wireless",
    "smartphone": "mdi:cellphone",
    "tablet": "mdi:tablet",
    "television": "mdi:television",
    "vg_console": "mdi:gamepad-variant",
    "workstation": "mdi:desktop-tower-monitor",
}
