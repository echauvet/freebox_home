"""Base entities shared by every Freebox platform.

Entities never poll: they read their state from :class:`~.router.FreeboxRouter`
and subscribe to the topics they depend on (:mod:`.pubsub`), so the state is
written only when their own data changed, or when the box becomes reachable
or unreachable. Interpreting the
node data is left to :mod:`.nodes` (pure, unit tested): entities stay thin.

Unique IDs are built by each platform exactly as in previous versions so that
existing entities, their history and customisations are kept.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
import logging
from typing import Any

from freebox_api.exceptions import InsufficientPermissionsError

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .nodes import endpoint_value, node_firmware, node_label, node_manufacturer_model
from .pubsub import TOPIC_AVAILABILITY, node_topic
from .router import FREEBOX_ERRORS, FreeboxRouter

_LOGGER = logging.getLogger(__name__)


class FreeboxEntity(Entity):
    """Entity attached to the router device."""

    _attr_should_poll = False
    # Topics this entity reads, besides availability (set by subclasses)
    _topics: tuple[str, ...] = ()

    def __init__(self, router: FreeboxRouter) -> None:
        """Bind the entity to the router."""
        self._router = router

    async def async_added_to_hass(self) -> None:
        """Write the state whenever one of the entity's topics is published."""
        await super().async_added_to_hass()
        for topic in (TOPIC_AVAILABILITY, *self._topics):
            self.async_on_remove(
                self._router.signals.subscribe(topic, self.async_write_ha_state)
            )

    @property
    def available(self) -> bool:
        """Unavailable while the box does not answer."""
        return self._router.available

    @property
    def device_info(self) -> DeviceInfo:
        """Router device."""
        return self._router.device_info


class FreeboxHomeEntity(FreeboxEntity):
    """Entity backed by a Freebox Home node (alarm, sensor, shutter, camera...)."""

    def __init__(self, router: FreeboxRouter, node: Mapping[str, Any]) -> None:
        """Remember the node; its live data is read from the router."""
        super().__init__(router)
        self._node_id: int = node["id"]
        self._initial_node = node
        self._topics = (node_topic(self._node_id),)

    @property
    def node(self) -> Mapping[str, Any]:
        """Latest data of the node."""
        return self._router.home_nodes.get(self._node_id, self._initial_node)

    @property
    def available(self) -> bool:
        """Unavailable when the box is unreachable or no longer reports the node."""
        return super().available and (
            not self._router.present_node_ids
            or self._node_id in self._router.present_node_ids
        )

    @property
    def device_info(self) -> DeviceInfo:
        """One device per node, linked to the router."""
        node = self.node
        manufacturer, model = node_manufacturer_model(node)
        return DeviceInfo(
            identifiers={(DOMAIN, self._node_id)},
            manufacturer=manufacturer,
            model=model,
            name=node_label(node),
            sw_version=node_firmware(node),
            via_device_id=self._router.device_id,
        )

    def endpoint_value(self, endpoint_id: int | None) -> Any:
        """Current value of one of the node's endpoints, or None."""
        return endpoint_value(self.node, endpoint_id)

    async def async_send_command(
        self,
        endpoint_id: int | None,
        value: Any = None,
        *,
        stop_when_stable: bool = True,
        is_done: Callable[[], bool] | None = None,
    ) -> None:
        """Send a value to an endpoint, then follow the device with fast polling.

        See :meth:`FreeboxRouter.start_fast_refresh` for ``stop_when_stable``
        and ``is_done``.

        Raises:
            HomeAssistantError: if the endpoint is unknown, the application
                lacks permission, or the box does not answer.
        """
        if endpoint_id is None:
            raise HomeAssistantError(f"{self.name}: this command is not supported")
        try:
            await self._router.async_set_endpoint(self._node_id, endpoint_id, value)
        except InsufficientPermissionsError as err:
            raise HomeAssistantError(
                "Home Assistant lacks the Freebox permission to control home"
                f" devices: {err}"
            ) from err
        except FREEBOX_ERRORS as err:
            raise HomeAssistantError(f"Freebox command failed: {err}") from err

        await self._router.async_refresh_node(self._node_id)
        # Always follow the device: what the box reports right after a
        # command may be the requested value, not the real one.
        self._router.start_fast_refresh(self._node_id, stop_when_stable, is_done)

    async def async_will_remove_from_hass(self) -> None:
        """Stop the fast refresh of this node."""
        self._router.stop_fast_refresh(self._node_id)
        await super().async_will_remove_from_hass()
