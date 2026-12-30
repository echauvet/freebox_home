"""Device trackers for the hosts known by the Freebox (and the router itself).

Presence is pushed over the WebSocket when possible, polled otherwise.
"""

from __future__ import annotations

from typing import Any, override

from homeassistant.components.device_tracker import ScannerEntity, SourceType
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
import homeassistant.util.dt as dt_util

from .box.router import FreeboxConfigEntry, FreeboxRouter
from .const import TRACKER_HOST_TYPES
from .entity import FreeboxEntity, async_add_new_entities
from .logic.pubsub import TOPIC_HOST_LIST, host_topic

# Requests are serialised by the router: no limit needed here.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create trackers for known hosts and add new ones as they appear."""
    router = entry.runtime_data
    async_add_new_entities(
        entry,
        async_add_entities,
        TOPIC_HOST_LIST,
        lambda: router.devices,
        lambda mac: [FreeboxDevice(router, mac)],
    )


def tracker_translation_key(device: dict[str, Any]) -> str:
    """Translation key of a tracker: its host type, for an icon (icons.json)."""
    host_type = device.get("host_type")
    return host_type if host_type in TRACKER_HOST_TYPES else "other"


class FreeboxDevice(FreeboxEntity, ScannerEntity):
    """Host seen by the Freebox; its unique id is its MAC address."""

    def __init__(self, router: FreeboxRouter, mac: str) -> None:
        """Initialise from the router's host list."""
        super().__init__(router)
        self._mac = mac
        self._topics = (host_topic(mac),)
        device = router.devices[mac]
        self._host_name = (device.get("primary_name") or "").strip() or None
        self._attr_name = None  # the tracker is named after its device
        self._attr_translation_key = tracker_translation_key(device)

    @property
    def _device(self) -> dict[str, Any]:
        """Latest data of the host."""
        return self._router.devices.get(self._mac, {})

    @property
    @override
    def device_info(self) -> DeviceInfo:
        """Device matched by MAC: joins an existing one or creates one via the box."""
        connections = {(CONNECTION_NETWORK_MAC, self._mac)}
        if self._mac == self._router.mac:
            return DeviceInfo(connections=connections)
        if self._host_name is None:  # no name: translated "Unknown device"
            return DeviceInfo(
                connections=connections,
                translation_key="unknown_host",
                via_device_id=self._router.device_id,
            )
        return DeviceInfo(
            connections=connections,
            name=self._host_name,
            via_device_id=self._router.device_id,
        )

    @property
    @override
    def mac_address(self) -> str:
        """MAC address (also the unique id)."""
        return self._mac

    @property
    @override
    def is_connected(self) -> bool:
        """True when the Freebox sees the host as active."""
        return bool(self._device.get("active"))

    @property
    @override
    def source_type(self) -> SourceType:
        """Router-based tracking."""
        return SourceType.ROUTER

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Last activity for hosts; IP, uptime, firmware... for the router."""
        device = self._device
        if device.get("attrs") is not None:
            router_attrs: dict[str, Any] = device["attrs"]
            return router_attrs
        attrs: dict[str, Any] = {}
        if device.get("last_time_reachable"):
            attrs["last_time_reachable"] = dt_util.utc_from_timestamp(
                device["last_time_reachable"]
            )
        if device.get("last_activity"):
            attrs["last_time_activity"] = dt_util.utc_from_timestamp(
                device["last_activity"]
            )
        return attrs
