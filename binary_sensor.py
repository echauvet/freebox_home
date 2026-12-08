"""Binary sensors of Freebox Home nodes: motion, opening and tamper (cover)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import HOME_NODES_BINARY_SENSORS, FreeboxHomeCategory
from .entity import FreeboxHomeEntity
from .nodes import binary_state, node_label
from .router import FreeboxConfigEntry, FreeboxRouter


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create binary sensors from the signal endpoints of home nodes.

    * ``cover`` signal (any node): tamper detection of the case.
    * ``trigger`` signal: motion for PIR sensors, opening for door/window sensors.
    """
    router = entry.runtime_data
    entities: list[FreeboxHomeNodeBinarySensor] = []
    for node in router.home_nodes.values():
        category = node.get("category")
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
    async_add_entities(entities)


class FreeboxHomeNodeBinarySensor(FreeboxHomeEntity, BinarySensorEntity):
    """Binary sensor bound to one signal endpoint of a home node."""

    def __init__(
        self,
        router: FreeboxRouter,
        node: dict[str, Any],
        endpoint: dict[str, Any],
        description: BinarySensorEntityDescription,
    ) -> None:
        """Initialise (unique id format kept from older versions)."""
        super().__init__(router, node)
        self.entity_description = description
        self._endpoint_id: int = endpoint["id"]
        # The 'trigger' signal is True at rest and False on detection.
        self._inverted = endpoint.get("name") == "trigger"
        self._attr_unique_id = (
            f"{router.mac} {description.name} {self._node_id} {endpoint['id']}"
        )
        self._attr_name = f"{node_label(node)} {description.name}"

    @property
    def is_on(self) -> bool | None:
        """Current state, None when unknown."""
        return binary_state(self.endpoint_value(self._endpoint_id), self._inverted)
