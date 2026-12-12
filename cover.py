"""Freebox Home covers: shutters and openers.

Two kinds of nodes exist:

* ``shutter`` / ``opener``: position control. The Freebox scale is inverted
  compared to Home Assistant (Freebox 0 = open, 100 = closed).
* ``basic_shutter`` (e.g. Somfy RTS): up / down / stop only, plus a binary state.

After a command the node is polled quickly: until the target position is
reached for position covers, until the state stops changing otherwise.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, override

from homeassistant.components.cover import (
    ATTR_POSITION,
    CoverEntity,
    CoverEntityDescription,
    CoverEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import HOME_NODES_COVERS, FreeboxHomeCategory
from .entity import FreeboxHomeEntity, async_add_node_entities
from .logic.nodes import (
    binary_state,
    find_endpoint_id,
    freebox_to_ha_position,
    ha_to_freebox_position,
    position_reached,
)
from .router import FreeboxConfigEntry, FreeboxRouter

# Requests are serialised by the router: no limit needed here.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create covers for shutter, opener and basic shutter nodes, also new ones."""
    async_add_node_entities(entry, async_add_entities, _node_entities)


def _node_entities(router: FreeboxRouter, node: Mapping[str, Any]) -> list[CoverEntity]:
    """Cover of a shutter, opener or basic shutter node."""
    category = node.get("category")
    if category in (FreeboxHomeCategory.SHUTTER, FreeboxHomeCategory.OPENER):
        return [FreeboxHomeNodeCover(router, node, HOME_NODES_COVERS[category])]
    if category == FreeboxHomeCategory.BASIC_SHUTTER:
        return [FreeboxHomeNodeBasicCover(router, node, HOME_NODES_COVERS[category])]
    return []


class FreeboxCoverBase(FreeboxHomeEntity, CoverEntity):
    """Common setup of Freebox covers."""

    def __init__(
        self,
        router: FreeboxRouter,
        node: Mapping[str, Any],
        description: CoverEntityDescription,
    ) -> None:
        """Set the description and the unique id; named after the node."""
        super().__init__(router, node)
        self.entity_description = description
        self._attr_unique_id = f"{router.mac} {description.key} {self._node_id}"
        self._endpoints = node.get("show_endpoints")


class FreeboxHomeNodeCover(FreeboxCoverBase):
    """Cover with position control."""

    def __init__(
        self,
        router: FreeboxRouter,
        node: Mapping[str, Any],
        description: CoverEntityDescription,
    ) -> None:
        """Resolve the position and stop endpoints."""
        super().__init__(router, node, description)
        self._get_endpoint_id = find_endpoint_id(
            self._endpoints, "signal", "position_set"
        )
        self._set_endpoint_id = find_endpoint_id(
            self._endpoints, "slot", "position_set"
        )
        self._stop_endpoint_id = find_endpoint_id(self._endpoints, "slot", "stop")

        features = CoverEntityFeature(0)
        if self._set_endpoint_id is not None:
            features |= (
                CoverEntityFeature.OPEN
                | CoverEntityFeature.CLOSE
                | CoverEntityFeature.SET_POSITION
            )
        if self._stop_endpoint_id is not None:
            features |= CoverEntityFeature.STOP
        self._attr_supported_features = features

    @property
    @override
    def current_cover_position(self) -> int | None:
        """Position in Home Assistant scale (0 closed, 100 open)."""
        return freebox_to_ha_position(self.endpoint_value(self._get_endpoint_id))

    @property
    @override
    def is_closed(self) -> bool | None:
        """True when fully closed."""
        position = self.current_cover_position
        return None if position is None else position == 0

    @override
    async def async_set_cover_position(self, **kwargs: Any) -> None:
        """Move to a position (Home Assistant scale)."""
        target = int(kwargs[ATTR_POSITION])

        # Follow the travel until the target is reached (or the max duration).
        # A cover not yet at its target must move: if it never does, its
        # radio stack may be hung (see logic/health.py).
        await self.async_send_command(
            self._set_endpoint_id,
            ha_to_freebox_position(target),
            is_done=lambda: position_reached(self.current_cover_position, target),
            expect_change=not position_reached(self.current_cover_position, target),
        )

    @override
    async def async_open_cover(self, **kwargs: Any) -> None:
        """Open fully."""
        await self.async_set_cover_position(**{ATTR_POSITION: 100})

    @override
    async def async_close_cover(self, **kwargs: Any) -> None:
        """Close fully."""
        await self.async_set_cover_position(**{ATTR_POSITION: 0})

    @override
    async def async_stop_cover(self, **kwargs: Any) -> None:
        """Stop moving."""
        await self.async_send_command(self._stop_endpoint_id, True)


class FreeboxHomeNodeBasicCover(FreeboxCoverBase):
    """Cover without position feedback (up / down / stop)."""

    def __init__(
        self,
        router: FreeboxRouter,
        node: Mapping[str, Any],
        description: CoverEntityDescription,
    ) -> None:
        """Resolve the state and command endpoints."""
        super().__init__(router, node, description)
        self._state_endpoint_id = find_endpoint_id(self._endpoints, "signal", "state")
        self._up_endpoint_id = find_endpoint_id(self._endpoints, "slot", "up")
        self._down_endpoint_id = find_endpoint_id(self._endpoints, "slot", "down")
        self._stop_endpoint_id = find_endpoint_id(self._endpoints, "slot", "stop")

        features = CoverEntityFeature(0)
        if self._up_endpoint_id is not None:
            features |= CoverEntityFeature.OPEN
        if self._down_endpoint_id is not None:
            features |= CoverEntityFeature.CLOSE
        if self._stop_endpoint_id is not None:
            features |= CoverEntityFeature.STOP
        self._attr_supported_features = features

    @property
    @override
    def is_closed(self) -> bool | None:
        """Binary state reported by the node (truthy means closed)."""
        return binary_state(self.endpoint_value(self._state_endpoint_id))

    @override
    async def async_open_cover(self, **kwargs: Any) -> None:
        """Send 'up'."""
        await self.async_send_command(self._up_endpoint_id, True)

    @override
    async def async_close_cover(self, **kwargs: Any) -> None:
        """Send 'down'."""
        await self.async_send_command(self._down_endpoint_id, True)

    @override
    async def async_stop_cover(self, **kwargs: Any) -> None:
        """Send 'stop'."""
        await self.async_send_command(self._stop_endpoint_id, True)
