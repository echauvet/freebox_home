"""Freebox Home cameras.

The camera serves an HLS stream and JPEG snapshots over HTTP on the LAN,
protected by the login and password the box reports in the node properties.
Credentials are never logged.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any
from urllib.parse import quote

import aiohttp

from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import FreeboxHomeCategory
from .entity import FreeboxHomeEntity
from .nodes import node_label
from .router import FreeboxConfigEntry, FreeboxRouter

_LOGGER = logging.getLogger(__name__)

SNAPSHOT_TIMEOUT = 10  # seconds


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create one camera entity per Freebox Home camera node."""
    router = entry.runtime_data
    async_add_entities(
        FreeboxHomeNodeCamera(router, node)
        for node in router.home_nodes.values()
        if node.get("category") == FreeboxHomeCategory.CAMERA
    )


class FreeboxHomeNodeCamera(FreeboxHomeEntity, Camera):
    """Freebox Home camera (snapshots and HLS stream)."""

    _attr_supported_features = CameraEntityFeature.STREAM
    _attr_frame_interval = 0.5  # 2 snapshots per second while viewed

    def __init__(self, router: FreeboxRouter, node: dict[str, Any]) -> None:
        """Initialise the camera from its home node."""
        Camera.__init__(self)
        FreeboxHomeEntity.__init__(self, router, node)
        self._attr_unique_id = f"{router.mac} camera {self._node_id}"
        self._attr_name = node_label(node)
        self._last_image: bytes | None = None

    def _credentials(self) -> tuple[str, str, str]:
        """Return ``(ip, login, password)`` from the live node properties."""
        props = self.node.get("props") or {}
        return tuple(str(props.get(key) or "") for key in ("Ip", "Login", "Pass"))

    async def stream_source(self) -> str | None:
        """HLS stream URL, credentials URL-encoded."""
        ip, login, password = self._credentials()
        if not ip:
            return None
        return (
            f"http://{quote(login, safe='')}:{quote(password, safe='')}"
            f"@{ip}/img/stream.m3u8"
        )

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
                    auth=aiohttp.BasicAuth(login, password),
                ) as response:
                    response.raise_for_status()
                    self._last_image = await response.read()
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.debug("Snapshot from %s failed: %s", self.entity_id, err)
        return self._last_image
