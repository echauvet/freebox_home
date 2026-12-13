"""Freebox sensors.

Router temperatures, fans, connection, line (xDSL / FTTH), LAN ports, Wi-Fi
networks, downloads, missed calls, disk free space, and home node values.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
import logging
from typing import Any, override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import UnitOfDataRate, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
import homeassistant.util.dt as dt_util

from .const import (
    BSS_STATIONS_SENSOR,
    CALL_SENSORS,
    CONNECTION_INFO_SENSORS,
    CONNECTION_SENSORS,
    DISK_PARTITION_SENSORS,
    DOMAIN,
    DOWNLOAD_SENSORS,
    FAN_SENSOR,
    HOME_NODES_SENSORS,
    LAN_PORT_SPEED_SENSOR,
    LAN_PORT_TRAFFIC_SENSORS,
    LINE_SENSORS,
)
from .entity import (
    FreeboxEntity,
    FreeboxFeatureEntity,
    FreeboxHomeEntity,
    FreeboxLanPortEntity,
    async_add_new_entities,
    async_add_node_entities,
)
from .logic.features import DOWNLOADS_KEY, LINE_KEY, bss_label, bss_station_count
from .logic.nodes import (
    as_text,
    find_endpoint,
    keyfob_last_action,
    partition_free_percent,
    rate_to_kilobytes,
)
from .logic.pubsub import (
    TOPIC_CALLS,
    TOPIC_DISK_LIST,
    TOPIC_DOWNLOADS,
    TOPIC_LAN_PORTS,
    TOPIC_LINE,
    TOPIC_SETTINGS,
    TOPIC_STORAGE,
    TOPIC_SYSTEM,
)
from .logic.utilities import connection_state, disk_device_identifier, lan_port_speed
from .router import FreeboxConfigEntry, FreeboxRouter

_LOGGER = logging.getLogger(__name__)


# Requests are serialised by the router: no limit needed here.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create router, disk and home node sensors from the first poll."""
    router = entry.runtime_data
    entities: list[SensorEntity] = [
        FreeboxSensor(
            router,
            SensorEntityDescription(
                key=sensor_id,
                name=router.temperature_names.get(sensor_id, sensor_id),
                native_unit_of_measurement=UnitOfTemperature.CELSIUS,
                device_class=SensorDeviceClass.TEMPERATURE,
            ),
        )
        for sensor_id in router.sensors_temperature
    ]
    entities.extend(
        FreeboxSensor(router, description) for description in CONNECTION_SENSORS
    )
    entities.extend(
        FreeboxConnectionSensor(router, description)
        for description in CONNECTION_INFO_SENSORS
    )
    entities.extend(
        FreeboxFanSensor(router, fan_id, fan) for fan_id, fan in router.fans.items()
    )
    entities.extend(
        FreeboxLanPortSpeedSensor(router, port_id, LAN_PORT_SPEED_SENSOR)
        for port_id in router.lan_ports
    )
    entities.extend(
        FreeboxLanPortTrafficSensor(router, port_id, description)
        for port_id in router.lan_ports
        for description in LAN_PORT_TRAFFIC_SENSORS
    )
    entities.extend(
        FreeboxCallSensor(router, description) for description in CALL_SENSORS
    )
    # Line details of the medium in use at startup
    entities.extend(
        FreeboxLineSensor(router, description)
        for description in LINE_SENSORS.get(router.features.media or "", ())
    )
    entities.extend(
        FreeboxDownloadSensor(router, description) for description in DOWNLOAD_SENSORS
    )
    _LOGGER.debug("%s: %d router sensor(s)", router.name, len(entities))
    async_add_entities(entities)

    # Disks and home nodes: now, then each new partition or node
    known_partitions: set[tuple[Any, Any]] = set()

    @callback
    def _add_new_partitions() -> None:
        new: list[SensorEntity] = []
        for disk in list(router.disks.values()):
            for partition in disk.get("partitions") or []:
                if (key := (disk["id"], partition.get("id"))) in known_partitions:
                    continue
                known_partitions.add(key)
                new.extend(
                    FreeboxDiskSensor(router, disk, partition, description)
                    for description in DISK_PARTITION_SENSORS
                )
        if new:
            async_add_entities(new)

    entry.async_on_unload(
        router.signals.subscribe(TOPIC_DISK_LIST, _add_new_partitions)
    )
    _add_new_partitions()

    known_ports: set[int] = set(router.lan_ports)

    @callback
    def _add_new_ports() -> None:
        new: list[SensorEntity] = []
        for port_id in router.lan_ports:
            if port_id in known_ports:
                continue
            known_ports.add(port_id)
            new.append(
                FreeboxLanPortSpeedSensor(router, port_id, LAN_PORT_SPEED_SENSOR)
            )
            new.extend(
                FreeboxLanPortTrafficSensor(router, port_id, description)
                for description in LAN_PORT_TRAFFIC_SENSORS
            )
        if new:
            async_add_entities(new)

    entry.async_on_unload(router.signals.subscribe(TOPIC_LAN_PORTS, _add_new_ports))
    _add_new_ports()
    async_add_new_entities(
        entry,
        async_add_entities,
        TOPIC_SETTINGS,
        lambda: router.features.bss,
        lambda bss_id: [FreeboxBssStationsSensor(router, bss_id)],
    )
    async_add_node_entities(entry, async_add_entities, _node_entities)


def _node_entities(
    router: FreeboxRouter, node: Mapping[str, Any]
) -> list[FreeboxHomeNodeSensor]:
    """Battery level and keyfob last action of a node."""
    return [
        FreeboxHomeNodeSensor(
            router, node, endpoint, HOME_NODES_SENSORS[endpoint["name"]]
        )
        for endpoint in node.get("show_endpoints") or []
        if endpoint.get("ep_type") == "signal"
        and endpoint.get("name") in HOME_NODES_SENSORS
    ]


class FreeboxSensor(FreeboxEntity, SensorEntity):
    """Router-level sensor (temperature or connection rate)."""

    _topics = (TOPIC_SYSTEM,)

    def __init__(
        self, router: FreeboxRouter, description: SensorEntityDescription
    ) -> None:
        """Initialise; the unique id is built from the key."""
        super().__init__(router)
        self.entity_description = description
        self._attr_unique_id = f"{router.mac} {description.key}"

    @property
    @override
    def native_value(self) -> Any:
        """Current value; rates are converted from B/s to kB/s."""
        value = self._router.sensors.get(self.entity_description.key)
        if (
            self.entity_description.native_unit_of_measurement
            == UnitOfDataRate.KILOBYTES_PER_SECOND
        ):
            return rate_to_kilobytes(value)
        return value


class FreeboxConnectionSensor(FreeboxSensor):
    """Connection state, public addresses or line bandwidth."""

    @property
    @override
    def native_value(self) -> Any:
        """Current value; an undocumented connection state reads as unknown."""
        value = self._router.sensors_connection.get(self.entity_description.key)
        if self.entity_description.device_class == SensorDeviceClass.ENUM:
            return connection_state(value)
        return value


class FreeboxFanSensor(FreeboxEntity, SensorEntity):
    """Speed of one fan of the box, in rpm."""

    _topics = (TOPIC_SYSTEM,)

    def __init__(self, router: FreeboxRouter, fan_id: str, fan: dict[str, Any]) -> None:
        """Initialise from the fan reported at startup (id and name vary by model)."""
        super().__init__(router)
        self._fan_id = fan_id
        self.entity_description = replace(FAN_SENSOR, key=fan_id)
        self._attr_translation_placeholders = {"name": str(fan.get("name") or fan_id)}
        self._attr_unique_id = f"{router.mac} {fan_id}"

    @property
    @override
    def native_value(self) -> Any:
        """Current speed."""
        return (self._router.fans.get(self._fan_id) or {}).get("value")


class FreeboxLanPortSpeedSensor(FreeboxLanPortEntity, SensorEntity):
    """Negotiated speed of a LAN port, unknown while nothing is plugged in."""

    @property
    @override
    def native_value(self) -> int | None:
        """Speed in Mbit/s."""
        return lan_port_speed(self.port)


class FreeboxLanPortTrafficSensor(FreeboxLanPortEntity, SensorEntity):
    """Traffic received or sent on a LAN port (disabled by default).

    Its traffic is only requested from the box while this sensor is enabled.
    """

    @override
    async def async_added_to_hass(self) -> None:
        """Ask the router to fetch the traffic of this port."""
        await super().async_added_to_hass()
        self.async_on_remove(self._router.watch_lan_port_stats(self._port_id))

    @property
    @override
    def available(self) -> bool:
        """Unavailable until the traffic is known, or when its request failed."""
        return (
            super().available
            and self._router.lan_port_stats.get(self._port_id) is not None
        )

    @property
    @override
    def native_value(self) -> Any:
        """Rate in B/s."""
        stats = self._router.lan_port_stats.get(self._port_id) or {}
        return stats.get(self.entity_description.key)


class FreeboxCallSensor(FreeboxSensor):
    """Number of new (unread) calls of one type, with their list as attributes."""

    _topics = (TOPIC_CALLS,)

    def _calls(self) -> list[dict[str, Any]]:
        """New calls of this sensor's type."""
        return [
            call
            for call in self._router.call_list
            if call.get("new") and call.get("type") == self.entity_description.key
        ]

    @property
    @override
    def native_value(self) -> int:
        """Number of new calls of this type."""
        return len(self._calls())

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Caller name, keyed by call time (ISO 8601, UTC)."""
        return {
            dt_util.utc_from_timestamp(call["datetime"]).isoformat(): call.get("name")
            for call in self._calls()
            if "datetime" in call
        }


class FreeboxDiskSensor(FreeboxEntity, SensorEntity):
    """Free space of a disk partition, in percent."""

    _topics = (TOPIC_STORAGE,)

    def __init__(
        self,
        router: FreeboxRouter,
        disk: dict[str, Any],
        partition: dict[str, Any],
        description: SensorEntityDescription,
    ) -> None:
        """Initialise; named after the partition label."""
        super().__init__(router)
        self.entity_description = description
        self._disk_id = disk["id"]
        self._partition_id = partition["id"]
        self._disk = disk
        self._attr_unique_id = (
            f"{router.mac} {description.key} {self._disk_id} {self._partition_id}"
        )
        self._attr_translation_placeholders = {
            "partition": str(partition.get("label") or self._partition_id)
        }

    @property
    @override
    def device_info(self) -> DeviceInfo:
        """One device per disk, linked to the router."""
        return DeviceInfo(
            identifiers={
                (DOMAIN, disk_device_identifier(self._router.mac, self._disk_id))
            },
            model=as_text(self._disk.get("model")),
            translation_key="disk",
            translation_placeholders={"disk_id": str(self._disk_id)},
            sw_version=as_text(self._disk.get("firmware")),
            via_device_id=self._router.device_id,
            manufacturer="Freebox SAS",
        )

    @property
    @override
    def native_value(self) -> float | None:
        """Free space in percent."""
        return partition_free_percent(
            self._router.disks.get(self._disk_id), self._partition_id
        )


class FreeboxHomeNodeSensor(FreeboxHomeEntity, SensorEntity):
    """Signal endpoint of a home node (battery level, keyfob last action)."""

    def __init__(
        self,
        router: FreeboxRouter,
        node: Mapping[str, Any],
        endpoint: Mapping[str, Any],
        description: SensorEntityDescription,
    ) -> None:
        """Initialise from the signal endpoint."""
        super().__init__(router, node)
        self.entity_description = description
        self._endpoint_id: int = endpoint["id"]
        self._attr_unique_id = (
            f"{router.mac} {description.key} {self._node_id} {endpoint['id']}"
        )

    @property
    @override
    def native_value(self) -> Any:
        """Endpoint value; for a keyfob, the label of the last pressed button."""
        if self.entity_description.key == "pushed":
            return keyfob_last_action(find_endpoint(self.node, self._endpoint_id))
        return self.endpoint_value(self._endpoint_id)


class FreeboxLineSensor(FreeboxFeatureEntity, SensorEntity):
    """xDSL or FTTH line detail (attenuation, margin, optical power...)."""

    _topics = (TOPIC_LINE,)
    _watch_key = LINE_KEY

    def __init__(
        self, router: FreeboxRouter, description: SensorEntityDescription
    ) -> None:
        """Bind to one value of logic.features.xdsl_values / ftth_values."""
        super().__init__(router)
        self.entity_description = description
        self._attr_unique_id = f"{router.mac} {description.key}"

    @override
    def _has_data(self) -> bool:
        return self.entity_description.key in self._router.features.line

    @property
    @override
    def native_value(self) -> Any:
        """Current value."""
        return self._router.features.line.get(self.entity_description.key)


class FreeboxDownloadSensor(FreeboxFeatureEntity, SensorEntity):
    """Download manager rate or active task count."""

    _topics = (TOPIC_DOWNLOADS,)
    _watch_key = DOWNLOADS_KEY

    def __init__(
        self, router: FreeboxRouter, description: SensorEntityDescription
    ) -> None:
        """Bind to one field of downloads/stats."""
        super().__init__(router)
        self.entity_description = description
        self._attr_unique_id = f"{router.mac} download_{description.key}"

    @override
    def _has_data(self) -> bool:
        return self._router.features.downloads is not None

    @property
    @override
    def native_value(self) -> Any:
        """Current value."""
        return (self._router.features.downloads or {}).get(self.entity_description.key)


class FreeboxBssStationsSensor(FreeboxFeatureEntity, SensorEntity):
    """Devices connected to one Wi-Fi network (BSS)."""

    _topics = (TOPIC_SETTINGS,)
    _watch_key = "bss"
    entity_description = BSS_STATIONS_SENSOR

    def __init__(self, router: FreeboxRouter, bss_id: str) -> None:
        """Name it after the network."""
        super().__init__(router)
        self._bss_id = bss_id
        self._attr_unique_id = f"{router.mac} bss_stations {bss_id}"
        self._attr_translation_placeholders = {
            "name": bss_label(router.features.bss[bss_id], router.features.ap_names)
        }

    @property
    @override
    def native_value(self) -> int | None:
        """Connected stations."""
        return bss_station_count(self._router.features.bss.get(self._bss_id))
