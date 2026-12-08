"""Freebox sensors.

Router temperatures, connection rates, missed calls, disk free space, and home
node values (battery level, keyfob last action).
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import UnitOfDataRate, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
import homeassistant.util.dt as dt_util

from .const import (
    CALL_SENSORS,
    CONNECTION_SENSORS,
    DISK_PARTITION_SENSORS,
    DOMAIN,
    HOME_NODES_SENSORS,
)
from .entity import FreeboxEntity, FreeboxHomeEntity
from .nodes import (
    as_text,
    find_endpoint,
    keyfob_last_action,
    node_label,
    partition_free_percent,
    rate_to_kilobytes,
)
from .pubsub import TOPIC_CALLS, TOPIC_STORAGE, TOPIC_SYSTEM
from .router import FreeboxConfigEntry, FreeboxRouter

_LOGGER = logging.getLogger(__name__)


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
                key=sensor_name,
                name=f"Freebox {sensor_name}",
                native_unit_of_measurement=UnitOfTemperature.CELSIUS,
                device_class=SensorDeviceClass.TEMPERATURE,
            ),
        )
        for sensor_name in router.sensors_temperature
    ]
    entities.extend(
        FreeboxSensor(router, description) for description in CONNECTION_SENSORS
    )
    entities.extend(
        FreeboxCallSensor(router, description) for description in CALL_SENSORS
    )
    entities.extend(
        FreeboxDiskSensor(router, disk, partition, description)
        for disk in router.disks.values()
        for partition in disk.get("partitions") or []
        for description in DISK_PARTITION_SENSORS
    )
    entities.extend(
        FreeboxHomeNodeSensor(
            router, node, endpoint, HOME_NODES_SENSORS[endpoint["name"]]
        )
        for node in router.home_nodes.values()
        for endpoint in node.get("show_endpoints") or []
        if endpoint.get("ep_type") == "signal"
        and endpoint.get("name") in HOME_NODES_SENSORS
    )
    _LOGGER.debug("%s: %d sensor(s)", router.name, len(entities))
    async_add_entities(entities)


class FreeboxSensor(FreeboxEntity, SensorEntity):
    """Router-level sensor (temperature or connection rate)."""

    _topics = (TOPIC_SYSTEM,)

    def __init__(
        self, router: FreeboxRouter, description: SensorEntityDescription
    ) -> None:
        """Initialise (unique id format kept from older versions)."""
        super().__init__(router)
        self.entity_description = description
        self._attr_unique_id = f"{router.mac} {description.name} {router.mac}"

    @property
    def native_value(self) -> Any:
        """Current value; rates are converted from B/s to kB/s."""
        value = self._router.sensors.get(self.entity_description.key)
        if (
            self.entity_description.native_unit_of_measurement
            == UnitOfDataRate.KILOBYTES_PER_SECOND
        ):
            return rate_to_kilobytes(value)
        return value


class FreeboxCallSensor(FreeboxSensor):
    """Number of new (unread) calls of one type, with their list as attributes."""

    _topics = (TOPIC_CALLS,)

    def _calls(self) -> list[dict[str, Any]]:
        return [
            call
            for call in self._router.call_list
            if call.get("new") and call.get("type") == self.entity_description.key
        ]

    @property
    def native_value(self) -> int:
        """Number of new calls of this type."""
        return len(self._calls())

    @property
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
        """Initialise (unique id format kept from older versions)."""
        super().__init__(router)
        self.entity_description = description
        self._disk_id = disk["id"]
        self._partition_id = partition["id"]
        self._disk = disk
        self._attr_unique_id = (
            f"{router.mac} {description.name} {self._disk_id} {self._partition_id}"
        )
        self._attr_name = (
            f"{partition.get('label', self._partition_id)} {description.name}"
        )

    @property
    def device_info(self) -> DeviceInfo:
        """One device per disk, linked to the router."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._disk_id)},
            model=as_text(self._disk.get("model")),
            name=f"Disk {self._disk_id}",
            sw_version=as_text(self._disk.get("firmware")),
            via_device_id=self._router.device_id,
            manufacturer="Freebox SAS",
        )

    @property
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
        node: dict[str, Any],
        endpoint: dict[str, Any],
        description: SensorEntityDescription,
    ) -> None:
        """Initialise (unique id format kept from older versions)."""
        super().__init__(router, node)
        self.entity_description = description
        self._endpoint_id: int = endpoint["id"]
        self._attr_unique_id = (
            f"{router.mac} {description.name} {self._node_id} {endpoint['id']}"
        )
        self._attr_name = f"{node_label(node)} {description.name}"

    @property
    def native_value(self) -> Any:
        """Endpoint value; for a keyfob, the label of the last pressed button."""
        if self.entity_description.key == "pushed":
            return keyfob_last_action(find_endpoint(self.node, self._endpoint_id))
        return self.endpoint_value(self._endpoint_id)
