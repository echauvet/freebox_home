"""Base entities shared by every Freebox platform.

Entities never poll: they read the router and write their state when one of
their topics (:mod:`.logic.pubsub`) is published. Node data is interpreted in
:mod:`.logic.nodes`. Unique IDs come from stable keys, never display names.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Mapping
import logging
from typing import Any, override

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import InsufficientPermissionsError
from .box.connect import FREEBOX_ERRORS
from .box.router import FreeboxConfigEntry, FreeboxRouter
from .const import DOMAIN
from .logic.nodes import (
    Reaction,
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
    """Create the entities of each item ``keys()`` lists: now, then on ``topic``.

    An item listed again after its entities were deleted gets them again.
    """
    known: dict[K, set[str | None]] = {}  # unique ids of the entities of each item
    missing: set[K] = set()  # known, but no longer listed

    @callback
    def _deleted(key: K) -> bool:
        """No entity of this item is left in the registry."""
        registered = er.async_entries_for_config_entry(
            er.async_get(entry.runtime_data.hass), entry.entry_id
        )
        return known[key].isdisjoint(entity.unique_id for entity in registered)

    @callback
    def _add_new() -> None:
        entities: list[Entity] = []
        listed = list(keys())
        for key in listed:
            if key not in known or (key in missing and _deleted(key)):
                built = list(build(key))
                known[key] = {entity.unique_id for entity in built}
                entities.extend(built)
        missing.clear()
        missing.update(known.keys() - set(listed))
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
        lambda: router.home.nodes,
        lambda node_id: build(router, router.home.nodes[node_id]),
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
                self._router.signals.subscribe(topic, self._async_handle_update)
            )

    @callback
    def _async_handle_update(self) -> None:
        """One of the entity's topics was published: write the state."""
        self.async_write_ha_state()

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
    """Entity of an optional API group: disabled, fetched only while enabled."""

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
        """Unavailable until the data is known, or when refused by the box."""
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
        return self._router.home.nodes.get(self._node_id, self._initial_node)

    @property
    @override
    def available(self) -> bool:
        """Unavailable when the box or its home API fails, or drops the node."""
        home = self._router.home
        return super().available and home.node_available(self._node_id)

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

    async def async_update(self) -> None:
        """Read the node now: only on demand (homeassistant.update_entity)."""
        if self.available:
            await self._router.home.async_refresh_node(self._node_id, follow=True)

    @callback
    def _async_sync_device_name(self) -> None:
        """Give the device the node's label (``name_by_user`` still wins)."""
        device = self.device_entry
        label = node_label(self.node)
        if device is not None and device.name != label:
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
        reaction: Callable[[], Reaction | None] | None = None,
    ) -> None:
        """Send a value to an endpoint, then fast-poll the node.

        Keyword arguments: see :meth:`FreeboxHome.start_fast_refresh`.

        Raises:
            HomeAssistantError: unknown endpoint, missing permission, no answer.
        """
        if endpoint_id is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_not_supported",
                translation_placeholders={"entity_id": self.entity_id},
            )
        # Compare with the state *before* the command: the box may report the
        # requested value right away, not the real one.
        before = node_signature(self.node)
        try:
            await self._router.home.async_set_endpoint(
                self._node_id, endpoint_id, value
            )
        except FREEBOX_ERRORS as err:
            raise command_error(err) from err

        await self._router.home.async_refresh_node(self._node_id)
        self._router.home.start_fast_refresh(
            self._node_id,
            stop_when_stable,
            is_done,
            initial_signature=before,
            reaction=reaction,
        )

    @override
    async def async_will_remove_from_hass(self) -> None:
        """Stop the fast refresh of this node."""
        self._router.home.stop_fast_refresh(self._node_id)
        await super().async_will_remove_from_hass()
