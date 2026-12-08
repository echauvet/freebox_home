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
from homeassistant.const import PERCENTAGE, Platform, UnitOfDataRate
from homeassistant.helpers.entity import EntityCategory

DOMAIN = "freebox_home"
SERVICE_REBOOT = "reboot"

# Fast polling started after a command stops once the device state has changed,
# then stayed the same for this many seconds.
FAST_REFRESH_NO_CHANGE_TIMEOUT = 20

# The application token grants API access with every permission the user
# granted on the box: keep it readable by the owner only.
TOKEN_FILE_MODE = 0o600
TOKEN_DIR_MODE = 0o700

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

# Router sensors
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
CONNECTION_SENSORS_KEYS: list[str] = [desc.key for desc in CONNECTION_SENSORS]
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

# Home node binary sensors. The description *name* is part of the unique_id:
# never rename these.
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

# Covers, keyed by node category. The description *name* is part of the
# unique_id: never rename these.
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
