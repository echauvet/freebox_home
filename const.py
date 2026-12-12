"""Constants, enumerations and entity descriptions for the Freebox Home integration.

Option keys, bounds and defaults live in :mod:`.logic.validation`, which is kept free
of Home Assistant imports so it can be unit tested.
"""

from __future__ import annotations

import enum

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
    EntityCategory,
    Platform,
    UnitOfDataRate,
)

from .logic.nodes import KEYFOB_BUTTONS
from .logic.utilities import CONNECTION_STATES

DOMAIN = "freebox_home"

# Config entry version. Minor versions below 4 are entries of 1.x, which this
# version no longer migrates (see async_migrate_entry).
CONFIG_ENTRY_VERSION = 1
CONFIG_ENTRY_MINOR_VERSION = 4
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
}
# Name shown for the application in Freebox OS (``device_name``); defaults to
# the host name of the Home Assistant machine.
CONF_REGISTRATION_NAME = "registration_name"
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
    BASIC_SHUTTER = "basic_shutter"
    CAMERA = "camera"
    DWS = "dws"
    OPENER = "opener"
    PIR = "pir"
    SHUTTER = "shutter"


# Storage folder (under .storage/) holding the application token files
STORAGE_KEY = DOMAIN
STORAGE_VERSION = 1

# Entity descriptions. Unique IDs are built from the *key*: never change a key.
# Names come from ``translation_key`` (``entity`` in translations/*.json);
# ``name=None`` gives the entity the name of its device.

# Router sensors
CONNECTION_SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="rate_down",
        translation_key="rate_down",
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.KILOBYTES_PER_SECOND,
    ),
    SensorEntityDescription(
        key="rate_up",
        translation_key="rate_up",
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.KILOBYTES_PER_SECOND,
    ),
)
CONNECTION_INFO_SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="state",
        translation_key="connection_state",
        device_class=SensorDeviceClass.ENUM,
        options=list(CONNECTION_STATES),
    ),
    SensorEntityDescription(
        key="ipv4",
        translation_key="ipv4",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="ipv6",
        translation_key="ipv6",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="bandwidth_down",
        translation_key="bandwidth_down",
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.BITS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="bandwidth_up",
        translation_key="bandwidth_up",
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
# One per fan: key and name come from the fan reported by the box.
FAN_SENSOR = SensorEntityDescription(
    key="fan",
    translation_key="fan",
    native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
    state_class=SensorStateClass.MEASUREMENT,
    entity_category=EntityCategory.DIAGNOSTIC,
)
CALL_SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="missed",
        translation_key="missed",
    ),
)
DISK_PARTITION_SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="partition_free_space",
        translation_key="partition_free_space",
        native_unit_of_measurement=PERCENTAGE,
    ),
)

# LAN switch ports. Traffic needs one request per port: disabled by default.
LAN_PORT_SPEED_SENSOR = SensorEntityDescription(
    key="speed",
    translation_key="port_link_speed",
    device_class=SensorDeviceClass.DATA_RATE,
    native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
    entity_category=EntityCategory.DIAGNOSTIC,
)
LAN_PORT_TRAFFIC_SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="rx_bytes_rate",
        translation_key="port_rx_rate",
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.BYTES_PER_SECOND,
        suggested_unit_of_measurement=UnitOfDataRate.KILOBYTES_PER_SECOND,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="tx_bytes_rate",
        translation_key="port_tx_rate",
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfDataRate.BYTES_PER_SECOND,
        suggested_unit_of_measurement=UnitOfDataRate.KILOBYTES_PER_SECOND,
        entity_registry_enabled_default=False,
    ),
)
LAN_PORT_LINK_SENSOR = BinarySensorEntityDescription(
    key="link",
    translation_key="port_link",
    device_class=BinarySensorDeviceClass.CONNECTIVITY,
    entity_category=EntityCategory.DIAGNOSTIC,
)
RAID_DEGRADED_SENSOR = BinarySensorEntityDescription(
    key="raid_degraded",
    translation_key="raid_degraded",
    device_class=BinarySensorDeviceClass.PROBLEM,
    entity_category=EntityCategory.DIAGNOSTIC,
)

# Home node sensors, keyed by endpoint name
HOME_NODES_SENSORS: dict[str, SensorEntityDescription] = {
    "battery": SensorEntityDescription(
        key="battery",
        translation_key="battery",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
    ),
    "pushed": SensorEntityDescription(
        key="pushed",
        translation_key="last_action",
        device_class=SensorDeviceClass.ENUM,
        options=list(KEYFOB_BUTTONS),
    ),
}

# Home node binary sensors
HOME_NODES_BINARY_SENSORS: dict[str, BinarySensorEntityDescription] = {
    "cover": BinarySensorEntityDescription(
        key="cover",
        translation_key="cover",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=BinarySensorDeviceClass.OPENING,
    ),
    "opening": BinarySensorEntityDescription(
        key="opening",
        name=None,
        device_class=BinarySensorDeviceClass.OPENING,
    ),
    "motion": BinarySensorEntityDescription(
        key="motion",
        name=None,
        device_class=BinarySensorDeviceClass.MOTION,
    ),
}

# Covers, keyed by node category
HOME_NODES_COVERS: dict[str, CoverEntityDescription] = {
    "shutter": CoverEntityDescription(
        key="shutter", name=None, device_class=CoverDeviceClass.SHUTTER
    ),
    "opener": CoverEntityDescription(
        key="opener", name=None, device_class=CoverDeviceClass.WINDOW
    ),
    "basic_shutter": CoverEntityDescription(
        key="basic_shutter",
        name=None,
        device_class=CoverDeviceClass.SHUTTER,
    ),
}

# Host types with their own tracker icon (icons.json); others use "other"
TRACKER_HOST_TYPES = frozenset(
    {
        "freebox_delta",
        "freebox_hd",
        "freebox_mini",
        "freebox_player",
        "ip_camera",
        "ip_phone",
        "laptop",
        "multimedia_device",
        "nas",
        "networking_device",
        "printer",
        "router",
        "smartphone",
        "tablet",
        "television",
        "vg_console",
        "workstation",
    }
)
