"""Freebox Home cameras.

The camera serves an HLS stream and JPEG snapshots over HTTP on the LAN,
protected by the login and password the box reports in the node properties.
Credentials are never logged.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
import logging
from typing import Any, override
from urllib.parse import quote

import aiohttp

from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import FreeboxHomeCategory
from .entity import FreeboxHomeEntity, async_add_node_entities
from .router import FreeboxConfigEntry, FreeboxRouter

_LOGGER = logging.getLogger(__name__)

SNAPSHOT_TIMEOUT = 10  # seconds


# Requests are serialised by the router: no limit needed here.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create one camera entity per Freebox Home camera node, also for new nodes."""
    async_add_node_entities(entry, async_add_entities, _node_entities)


def _node_entities(
    router: FreeboxRouter, node: Mapping[str, Any]
) -> list[FreeboxHomeNodeCamera]:
    """Camera of a camera node."""
    if node.get("category") != FreeboxHomeCategory.CAMERA:
        return []
    return [FreeboxHomeNodeCamera(router, node)]


class FreeboxHomeNodeCamera(FreeboxHomeEntity, Camera):
    """Freebox Home camera (snapshots and HLS stream)."""

    _attr_supported_features = CameraEntityFeature.STREAM
    _attr_frame_interval = 0.5  # 2 snapshots per second while viewed

    def __init__(self, router: FreeboxRouter, node: Mapping[str, Any]) -> None:
        """Initialise the camera from its home node."""
        Camera.__init__(self)
        FreeboxHomeEntity.__init__(self, router, node)
        self._attr_unique_id = f"{router.mac} camera {self._node_id}"
        self._attr_name = None  # the camera is its device
        self._last_image: bytes | None = None

    def _credentials(self) -> tuple[str, str, str]:
        """Return ``(ip, login, password)`` from the live node properties."""
        props = self.node.get("props") or {}
        ip, login, password = (
            str(props.get(key) or "") for key in ("Ip", "Login", "Pass")
        )
        return ip, login, password

    @override
    async def stream_source(self) -> str | None:
        """HLS stream URL, credentials URL-encoded."""
        ip, login, password = self._credentials()
        if not ip:
            return None
        return (
            f"http://{quote(login, safe='')}:{quote(password, safe='')}"
            f"@{ip}/img/stream.m3u8"
        )

    @override
    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        """Return a JPEG snapshot, or the previous one if the camera does not answer."""
        ip, login, password = self._credentials()
        if not ip:
            return None
        session = async_get_clientsession(self.hass)
        try:
            async with asyncio.timeout(SNAPSHOT_TIMEOUT):
                async with session.get(
                    f"http://{ip}/img/snapshot.cgi",
                    params={"size": 4, "quality": 1},
                    headers={
                        "Authorization": aiohttp.encode_basic_auth(login, password)
                    },
                ) as response:
                    response.raise_for_status()
                    self._last_image = await response.read()
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.debug("Snapshot from %s failed: %s", self.entity_id, err)
        return self._last_image
