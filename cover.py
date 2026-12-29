"""Freebox Home covers: shutters and openers.

``shutter`` / ``opener``: position, Freebox scale inverted (0 open, 100 closed),
and opening / closing while it travels (:class:`.logic.nodes.CoverMotion`);
``basic_shutter`` (e.g. Somfy RTS): up / down / stop and a binary state.
"""

from __future__ import annotations

from collections.abc import Mapping
import time
from typing import Any, override

from homeassistant.components.cover import (
    ATTR_POSITION,
    CoverEntity,
    CoverEntityDescription,
    CoverEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .box.router import FreeboxConfigEntry, FreeboxRouter
from .const import HOME_NODES_COVERS, FreeboxHomeCategory
from .entity import FreeboxHomeEntity, async_add_node_entities
from .logic.nodes import (
    CoverMotion,
    binary_state,
    find_endpoint_id,
    freebox_to_ha_position,
    ha_to_freebox_position,
)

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

        self._motion = CoverMotion(position=self.current_cover_position)
        # Last command on its way: the node is not followed yet
        self._sending: object | None = None

    @callback
    @override
    def _async_handle_update(self) -> None:
        """Follow the travel from the reported position, then write the state."""
        self._motion.update(time.monotonic(), self.current_cover_position)
        if (
            self._sending is None
            and self._node_id not in self._router.home.fast_refresh_node_ids
        ):
            self._motion.finish()
        super()._async_handle_update()

    @property
    @override
    def current_cover_position(self) -> int | None:
        """Position in Home Assistant scale (0 closed, 100 open)."""
        return freebox_to_ha_position(self.endpoint_value(self._get_endpoint_id))

    @property
    @override
    def is_opening(self) -> bool:
        """True while travelling up."""
        return self._motion.direction > 0

    @property
    @override
    def is_closing(self) -> bool:
        """True while travelling down."""
        return self._motion.direction < 0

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
        if self._set_endpoint_id is not None:
            self._motion.command(time.monotonic(), target)
            self.async_write_ha_state()

        # A cover not at its target must move: if it never does, the radio
        # stack may be hung (logic/health.py).
        self._sending = command = object()
        try:
            await self.async_send_command(
                self._set_endpoint_id,
                ha_to_freebox_position(target),
                is_done=lambda: self._motion.settled,
                reaction=lambda: self._motion.reaction,
            )
        except BaseException:  # refused, or cancelled (a script that restarts)
            if self._sending is command:  # else a newer command is on its way
                self._motion.finish()
                self.async_write_ha_state()
            raise
        finally:
            if self._sending is command:
                self._sending = None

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
        self._motion.stop()
        self.async_write_ha_state()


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
