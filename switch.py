"""Switches: router Wi-Fi and boolean endpoints of Freebox Home nodes."""

from __future__ import annotations

import logging
from typing import Any

from freebox_api.exceptions import InsufficientPermissionsError

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import FreeboxEntity, FreeboxHomeEntity
from .nodes import binary_state, find_endpoint_id, node_label
from .pubsub import TOPIC_WIFI
from .router import FREEBOX_ERRORS, FreeboxConfigEntry, FreeboxRouter

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the Wi-Fi switch and one switch per boolean slot of each home node.

    Shutters are skipped: they are handled by the cover platform.
    """
    router = entry.runtime_data
    entities: list[SwitchEntity] = [FreeboxWifiSwitch(router)]
    entities.extend(
        FreeboxHomeNodeSwitch(router, node, endpoint)
        for node in router.home_nodes.values()
        if node.get("category") != "shutter"
        for endpoint in node.get("show_endpoints") or []
        if endpoint.get("ep_type") == "slot" and endpoint.get("value_type") == "bool"
    )
    async_add_entities(entities)


class FreeboxHomeNodeSwitch(FreeboxHomeEntity, SwitchEntity):
    """Boolean slot of a home node; its state comes from the signal of the same name."""

    def __init__(
        self, router: FreeboxRouter, node: dict[str, Any], endpoint: dict[str, Any]
    ) -> None:
        """Initialise from the slot endpoint (unique id format kept from older versions)."""
        super().__init__(router, node)
        name = endpoint["name"]
        self._set_endpoint_id: int = endpoint["id"]
        self._get_endpoint_id = find_endpoint_id(
            node.get("show_endpoints"), "signal", name
        )
        self._attr_unique_id = f"{router.mac} {name} {self._node_id} {endpoint['id']}"
        self._attr_name = f"{node_label(node)} {name}"

    @property
    def is_on(self) -> bool | None:
        """State reported by the node."""
        return binary_state(self.endpoint_value(self._get_endpoint_id))

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on."""
        await self.async_send_command(self._set_endpoint_id, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        await self.async_send_command(self._set_endpoint_id, False)


class FreeboxWifiSwitch(FreeboxEntity, SwitchEntity):
    """Global Wi-Fi of the router.

    Beware: turning it off also disconnects Home Assistant if it reaches the
    box over Wi-Fi.
    """

    _topics = (TOPIC_WIFI,)

    def __init__(self, router: FreeboxRouter) -> None:
        """Initialise (unique id format kept from older versions)."""
        super().__init__(router)
        self._attr_name = "Freebox WiFi"
        self._attr_unique_id = f"{router.mac} Freebox WiFi"

    @property
    def is_on(self) -> bool | None:
        """Wi-Fi state from the last poll."""
        return self._router.wifi_enabled

    async def _async_set_state(self, enabled: bool) -> None:
        """Switch the Wi-Fi, turning Freebox errors into Home Assistant errors."""
        try:
            await self._router.set_wifi_enabled(enabled)
        except InsufficientPermissionsError as err:
            raise HomeAssistantError(
                f"Home Assistant lacks the Freebox permission to change Wi-Fi: {err}"
            ) from err
        except FREEBOX_ERRORS as err:
            raise HomeAssistantError(f"Freebox command failed: {err}") from err

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable Wi-Fi."""
        await self._async_set_state(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable Wi-Fi."""
        await self._async_set_state(False)
