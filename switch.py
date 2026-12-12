"""Switches: router Wi-Fi and boolean endpoints of Freebox Home nodes."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any, override

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import FreeboxHomeCategory
from .entity import (
    FreeboxEntity,
    FreeboxHomeEntity,
    async_add_node_entities,
    command_error,
)
from .logic.nodes import binary_state, find_endpoint_id
from .logic.pubsub import TOPIC_WIFI
from .router import FREEBOX_ERRORS, FreeboxConfigEntry, FreeboxRouter

_LOGGER = logging.getLogger(__name__)


# Requests are serialised by the router: no limit needed here.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the Wi-Fi switch and one switch per boolean slot of each home node.

    Shutters are skipped: they are handled by the cover platform.
    """
    async_add_entities([FreeboxWifiSwitch(entry.runtime_data)])
    async_add_node_entities(entry, async_add_entities, _node_entities)


def _node_entities(
    router: FreeboxRouter, node: Mapping[str, Any]
) -> list[FreeboxHomeNodeSwitch]:
    """One switch per boolean slot of a node (shutters excepted)."""
    if node.get("category") == FreeboxHomeCategory.SHUTTER:
        return []
    return [
        FreeboxHomeNodeSwitch(router, node, endpoint)
        for endpoint in node.get("show_endpoints") or []
        if endpoint.get("ep_type") == "slot" and endpoint.get("value_type") == "bool"
    ]


class FreeboxHomeNodeSwitch(FreeboxHomeEntity, SwitchEntity):
    """Boolean slot of a home node; its state comes from the signal of the same name."""

    def __init__(
        self,
        router: FreeboxRouter,
        node: Mapping[str, Any],
        endpoint: Mapping[str, Any],
    ) -> None:
        """Initialise from the slot endpoint, named after it."""
        super().__init__(router, node)
        name = endpoint["name"]
        self._set_endpoint_id: int = endpoint["id"]
        self._get_endpoint_id = find_endpoint_id(
            node.get("show_endpoints"), "signal", name
        )
        self._attr_unique_id = f"{router.mac} {name} {self._node_id} {endpoint['id']}"
        self._attr_name = name

    @property
    @override
    def is_on(self) -> bool | None:
        """State reported by the node."""
        return binary_state(self.endpoint_value(self._get_endpoint_id))

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on."""
        await self.async_send_command(self._set_endpoint_id, True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        await self.async_send_command(self._set_endpoint_id, False)


class FreeboxWifiSwitch(FreeboxEntity, SwitchEntity):
    """Global Wi-Fi of the router.

    Beware: turning it off also disconnects Home Assistant if it reaches the
    box over Wi-Fi.
    """

    _topics = (TOPIC_WIFI,)
    _attr_translation_key = "wifi"

    def __init__(self, router: FreeboxRouter) -> None:
        """Initialise the switch."""
        super().__init__(router)
        self._attr_unique_id = f"{router.mac} wifi"

    @property
    @override
    def is_on(self) -> bool | None:
        """Wi-Fi state from the last poll."""
        return self._router.wifi_enabled

    async def _async_set_state(self, enabled: bool) -> None:
        """Switch the Wi-Fi, turning Freebox errors into Home Assistant errors."""
        try:
            await self._router.set_wifi_enabled(enabled)
        except FREEBOX_ERRORS as err:
            raise command_error(err) from err

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable Wi-Fi."""
        await self._async_set_state(True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable Wi-Fi."""
        await self._async_set_state(False)
