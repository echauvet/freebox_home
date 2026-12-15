"""Binary sensors: home nodes, LAN port links, degraded RAID, FTTH link."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, override

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .box.router import FreeboxConfigEntry, FreeboxRouter
from .const import (
    FTTH_LINK_SENSOR,
    HOME_NODES_BINARY_SENSORS,
    LAN_PORT_LINK_SENSOR,
    RAID_DEGRADED_SENSOR,
    FreeboxHomeCategory,
)
from .entity import (
    FreeboxEntity,
    FreeboxFeatureEntity,
    FreeboxHomeEntity,
    FreeboxLanPortEntity,
    async_add_new_entities,
    async_add_node_entities,
)
from .logic.features import LINE_KEY
from .logic.nodes import binary_state
from .logic.pubsub import TOPIC_LAN_PORTS, TOPIC_LINE, TOPIC_STORAGE

# Requests are serialised by the router: no limit needed here.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the router (LAN port, RAID, FTTH) and home node binary sensors."""
    router = entry.runtime_data
    if router.features.media == "ftth":
        async_add_entities([FreeboxFtthLinkSensor(router)])
    async_add_new_entities(
        entry,
        async_add_entities,
        TOPIC_STORAGE,
        lambda: router.raids,
        lambda raid_id: [FreeboxRaidDegradedSensor(router, router.raids[raid_id])],
    )
    async_add_new_entities(
        entry,
        async_add_entities,
        TOPIC_LAN_PORTS,
        lambda: router.lan_ports,
        lambda port_id: [
            FreeboxLanPortLinkSensor(router, port_id, LAN_PORT_LINK_SENSOR)
        ],
    )
    async_add_node_entities(entry, async_add_entities, _node_entities)


def _node_entities(
    router: FreeboxRouter, node: Mapping[str, Any]
) -> list[FreeboxHomeNodeBinarySensor]:
    """``cover`` signal: case tamper; ``trigger``: motion (PIR) or opening (DWS)."""
    category = node.get("category")
    entities: list[FreeboxHomeNodeBinarySensor] = []
    for endpoint in node.get("show_endpoints") or []:
        if endpoint.get("ep_type") != "signal":
            continue
        description: BinarySensorEntityDescription | None = None
        if endpoint.get("name") == "cover":
            description = HOME_NODES_BINARY_SENSORS["cover"]
        elif endpoint.get("name") == "trigger":
            if category == FreeboxHomeCategory.PIR:
                description = HOME_NODES_BINARY_SENSORS["motion"]
            elif category == FreeboxHomeCategory.DWS:
                description = HOME_NODES_BINARY_SENSORS["opening"]
        if description is not None:
            entities.append(
                FreeboxHomeNodeBinarySensor(router, node, endpoint, description)
            )
    return entities


class FreeboxHomeNodeBinarySensor(FreeboxHomeEntity, BinarySensorEntity):
    """Binary sensor bound to one signal endpoint of a home node."""

    def __init__(
        self,
        router: FreeboxRouter,
        node: Mapping[str, Any],
        endpoint: Mapping[str, Any],
        description: BinarySensorEntityDescription,
    ) -> None:
        """Initialise from the signal endpoint."""
        super().__init__(router, node)
        self.entity_description = description
        self._endpoint_id: int = endpoint["id"]
        # The 'trigger' signal is True at rest and False on detection.
        self._inverted = endpoint.get("name") == "trigger"
        self._attr_unique_id = (
            f"{router.mac} {description.key} {self._node_id} {endpoint['id']}"
        )

    @property
    @override
    def is_on(self) -> bool | None:
        """Current state, None when unknown."""
        return binary_state(self.endpoint_value(self._endpoint_id), self._inverted)


class FreeboxLanPortLinkSensor(FreeboxLanPortEntity, BinarySensorEntity):
    """Something is plugged in a LAN port (link up)."""

    @property
    @override
    def is_on(self) -> bool | None:
        """Link state, None when the port is unknown."""
        port = self.port
        return None if port is None else port.get("link") == "up"


class FreeboxRaidDegradedSensor(FreeboxEntity, BinarySensorEntity):
    """A RAID array of the box runs degraded (a disk failed or is missing)."""

    _topics = (TOPIC_STORAGE,)
    entity_description = RAID_DEGRADED_SENSOR

    def __init__(self, router: FreeboxRouter, raid: dict[str, Any]) -> None:
        """Initialise from the array reported at startup."""
        super().__init__(router)
        self._raid_id = raid["id"]
        self._attr_unique_id = f"{router.mac} raid_degraded {self._raid_id}"
        self._attr_translation_placeholders = {
            "name": str(raid.get("name") or self._raid_id)
        }

    @property
    @override
    def is_on(self) -> bool | None:
        """Degraded state, None when unknown."""
        degraded = (self._router.raids.get(self._raid_id) or {}).get("degraded")
        return degraded if isinstance(degraded, bool) else None


class FreeboxFtthLinkSensor(FreeboxFeatureEntity, BinarySensorEntity):
    """The fibre (FTTH) optical link is up."""

    _topics = (TOPIC_LINE,)
    _watch_key = LINE_KEY
    entity_description = FTTH_LINK_SENSOR

    def __init__(self, router: FreeboxRouter) -> None:
        """Initialise."""
        super().__init__(router)
        self._attr_unique_id = f"{router.mac} ftth_link"

    @override
    def _has_data(self) -> bool:
        return self.is_on is not None

    @property
    @override
    def is_on(self) -> bool | None:
        """Link state."""
        return self._router.features.line.get("ftth_link")
