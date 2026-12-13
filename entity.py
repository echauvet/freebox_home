"""Base entities shared by every Freebox platform.

Entities never poll: they read their state from :class:`~.router.FreeboxRouter`
and subscribe to the topics they depend on (:mod:`.logic.pubsub`), so the state is
written only when their own data changed, or when the box becomes reachable
or unreachable. Interpreting the node data is left to :mod:`.logic.nodes` (pure,
unit tested): entities stay thin.

Entities are named the Home Assistant way (``has_entity_name``): the device
name, followed by the translated entity name when the entity is not the main
feature of its device. Unique IDs are built from stable keys, never from a
display name.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Mapping
import logging
from typing import Any, override

from freebox_api.exceptions import InsufficientPermissionsError

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .logic.nodes import (
    endpoint_value,
    node_firmware,
    node_label,
    node_manufacturer_model,
    node_signature,
)
from .logic.pubsub import (
    TOPIC_AVAILABILITY,
    TOPIC_LAN_PORTS,
    TOPIC_NODE_LIST,
    node_topic,
)
from .logic.utilities import lan_port_name, node_device_identifier
from .router import FREEBOX_ERRORS, FreeboxConfigEntry, FreeboxRouter

_LOGGER = logging.getLogger(__name__)


def command_error(err: Exception) -> HomeAssistantError:
    """Translated error for a command the box refused or did not answer."""
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key=(
            "missing_permission"
            if isinstance(err, InsufficientPermissionsError)
            else "command_failed"
        ),
        translation_placeholders={"error": str(err)},
    )


@callback
def async_add_new_entities[K: Hashable](
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
    topic: str,
    keys: Callable[[], Iterable[K]],
    build: Callable[[K], Iterable[Entity]],
) -> None:
    """Create the entities of each item ``keys()`` lists: now, then on ``topic``."""
    known: set[K] = set()

    @callback
    def _add_new() -> None:
        entities: list[Entity] = []
        for key in list(keys()):
            if key not in known:
                known.add(key)
                entities.extend(build(key))
        if entities:
            async_add_entities(entities)

    entry.async_on_unload(entry.runtime_data.signals.subscribe(topic, _add_new))
    _add_new()


@callback
def async_add_node_entities(
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
    build: Callable[[FreeboxRouter, Mapping[str, Any]], Iterable[Entity]],
) -> None:
    """Create the entities of each home node, also of new nodes."""
    router = entry.runtime_data
    async_add_new_entities(
        entry,
        async_add_entities,
        TOPIC_NODE_LIST,
        lambda: router.home_nodes,
        lambda node_id: build(router, router.home_nodes[node_id]),
    )


class FreeboxEntity(Entity):
    """Entity attached to the router device."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    # Topics this entity reads, besides availability (set by subclasses)
    _topics: tuple[str, ...] = ()

    def __init__(self, router: FreeboxRouter) -> None:
        """Bind the entity to the router."""
        self._router = router

    @override
    async def async_added_to_hass(self) -> None:
        """Write the state whenever one of the entity's topics is published."""
        await super().async_added_to_hass()
        for topic in (TOPIC_AVAILABILITY, *self._topics):
            self.async_on_remove(
                self._router.signals.subscribe(topic, self.async_write_ha_state)
            )

    @property
    @override
    def available(self) -> bool:
        """Unavailable while the box does not answer."""
        return self._router.available

    @property
    @override
    def device_info(self) -> DeviceInfo:
        """Router device."""
        return self._router.device_info


class FreeboxFeatureEntity(FreeboxEntity):
    """Entity of an optional API group: disabled by default.

    While enabled it watches ``_watch_key``, so the box is asked for that
    data; available once the data is known.
    """

    _attr_entity_registry_enabled_default = False
    _watch_key: str

    @override
    async def async_added_to_hass(self) -> None:
        """Start fetching the watched data."""
        await super().async_added_to_hass()
        self.async_on_remove(self._router.features.watch(self._watch_key))

    def _has_data(self) -> bool:
        """True once the entity's data is known (subclasses refine)."""
        return True

    @property
    @override
    def available(self) -> bool:
        """Unavailable until the data is known, or when unsupported."""
        return (
            super().available
            and self._watch_key not in self._router.features.unsupported
            and self._has_data()
        )


class FreeboxLanPortEntity(FreeboxEntity):
    """Entity of one LAN switch port of the router."""

    _topics = (TOPIC_LAN_PORTS,)

    def __init__(
        self, router: FreeboxRouter, port_id: int, description: EntityDescription
    ) -> None:
        """Name the entity after the port (``Port 1 link``...)."""
        super().__init__(router)
        self.entity_description = description
        self._port_id = port_id
        self._attr_unique_id = f"{router.mac} lan_port {port_id} {description.key}"
        self._attr_translation_placeholders = {
            "port": lan_port_name(router.lan_ports[port_id])
        }

    @property
    def port(self) -> dict[str, Any] | None:
        """Latest status of the port."""
        return self._router.lan_ports.get(self._port_id)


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
    @override
    def available(self) -> bool:
        """Unavailable when the box is unreachable or no longer reports the node."""
        return super().available and (
            not self._router.present_node_ids
            or self._node_id in self._router.present_node_ids
        )

    @property
    @override
    def device_info(self) -> DeviceInfo:
        """One device per node, linked to the router."""
        node = self.node
        manufacturer, model = node_manufacturer_model(node)
        return DeviceInfo(
            identifiers={
                (DOMAIN, node_device_identifier(self._router.mac, self._node_id))
            },
            manufacturer=manufacturer,
            model=model,
            name=node_label(node),
            sw_version=node_firmware(node),
            via_device_id=self._router.device_id,
        )

    @override
    async def async_added_to_hass(self) -> None:
        """Also follow renames of the node in the Freebox app."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._router.signals.subscribe(
                node_topic(self._node_id), self._async_sync_device_name
            )
        )
        self._async_sync_device_name()

    @callback
    def _async_sync_device_name(self) -> None:
        """Give the device the node's current label.

        Only the default name changes: a name set by the user in Home
        Assistant (``name_by_user``) is kept.
        """
        if (device := self.device_entry) is None:
            return
        label = node_label(self.node)
        if device.name != label:
            dr.async_get(self.hass).async_update_device(device.id, name=label)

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
        expect_change: bool = False,
    ) -> None:
        """Send a value to an endpoint, then follow the device with fast polling.

        See :meth:`FreeboxRouter.start_fast_refresh` for ``stop_when_stable``,
        ``is_done`` and ``expect_change``.

        Raises:
            HomeAssistantError: if the endpoint is unknown, the application
                lacks permission, or the box does not answer.
        """
        if endpoint_id is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_not_supported",
                translation_placeholders={"entity_id": self.entity_id},
            )
        # The fast refresh compares with the state *before* the command: the
        # box may report the requested value right away.
        before = node_signature(self.node)
        try:
            await self._router.async_set_endpoint(self._node_id, endpoint_id, value)
        except FREEBOX_ERRORS as err:
            raise command_error(err) from err

        await self._router.async_refresh_node(self._node_id)
        # Always follow the device: what the box reports right after a
        # command may be the requested value, not the real one.
        self._router.start_fast_refresh(
            self._node_id,
            stop_when_stable,
            is_done,
            initial_signature=before,
            expect_change=expect_change,
        )

    @override
    async def async_will_remove_from_hass(self) -> None:
        """Stop the fast refresh of this node."""
        self._router.stop_fast_refresh(self._node_id)
        await super().async_will_remove_from_hass()
