"""Freebox Players as media players (disabled by default).

Needs a reachable player with "network control" allowed. No power control:
the API lacks it (only the separate remote code can).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, override

from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .box.connect import FREEBOX_ERRORS
from .box.router import FreeboxConfigEntry, FreeboxRouter
from .const import DOMAIN
from .entity import FreeboxFeatureEntity, async_add_new_entities, command_error
from .logic.features import (
    player_key,
    player_label,
    player_media_title,
    player_power,
    volume_level,
)
from .logic.nodes import as_text
from .logic.pubsub import TOPIC_SETTINGS, player_topic
from .logic.utilities import player_device_identifier

# Requests are serialised by the router: no limit needed here.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create one media player per Freebox Player."""
    router = entry.runtime_data
    async_add_new_entities(
        entry,
        async_add_entities,
        TOPIC_SETTINGS,  # the player list is read at startup only
        lambda: router.features.players,
        lambda player_id: [FreeboxPlayer(router, player_id)],
    )


class FreeboxPlayer(FreeboxFeatureEntity, MediaPlayerEntity):
    """One Freebox Player."""

    _attr_name = None  # the player is its device
    _attr_supported_features = (
        MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_MUTE
        | MediaPlayerEntityFeature.VOLUME_STEP
        | MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.PAUSE
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.NEXT_TRACK
        | MediaPlayerEntityFeature.PREVIOUS_TRACK
        | MediaPlayerEntityFeature.PLAY_MEDIA
    )

    def __init__(self, router: FreeboxRouter, player_id: int) -> None:
        """Bind to the player."""
        super().__init__(router)
        self._player_id = player_id
        self._watch_key = player_key(player_id)
        self._topics = (player_topic(player_id),)
        self._attr_unique_id = f"{router.mac} player {player_id}"

    @property
    def _player(self) -> dict[str, Any]:
        return self._router.features.players.get(self._player_id) or {}

    @property
    def _status(self) -> dict[str, Any] | None:
        return self._router.features.player_status.get(self._player_id)

    @property
    @override
    def device_info(self) -> DeviceInfo:
        """One device per player, linked to the router."""
        player = self._player
        mac = as_text(player.get("mac"))
        return DeviceInfo(
            identifiers={
                (DOMAIN, player_device_identifier(self._router.mac, self._player_id))
            },
            connections={(CONNECTION_NETWORK_MAC, mac.lower())} if mac else set(),
            manufacturer="Freebox SAS",
            model=as_text(player.get("device_model")),
            name=player_label(player),
            sw_version=as_text(player.get("api_version")),
            via_device_id=self._router.device_id,
        )

    @override
    def _has_data(self) -> bool:
        return bool(self._player) and self._player.get("reachable") is not False

    @property
    @override
    def state(self) -> MediaPlayerState | None:
        """On, off (standby) or unknown."""
        power = player_power(self._status)
        if power is None:
            return None
        return MediaPlayerState.ON if power else MediaPlayerState.OFF

    @property
    @override
    def volume_level(self) -> float | None:
        """Volume, 0..1."""
        return volume_level(self._router.features.player_volume.get(self._player_id))

    @property
    @override
    def is_volume_muted(self) -> bool | None:
        """Muted."""
        mute = (self._router.features.player_volume.get(self._player_id) or {}).get(
            "mute"
        )
        return mute if isinstance(mute, bool) else None

    @property
    @override
    def media_title(self) -> str | None:
        """Channel on screen, if any."""
        return player_media_title(self._status)

    async def _async_command(self, request: Callable[[], Awaitable[Any]]) -> None:
        try:
            await self._router.features.async_player_command(self._player_id, request)
        except FREEBOX_ERRORS as err:
            raise command_error(err) from err

    def _control(self, command: str) -> Callable[[], Awaitable[Any]]:
        player_api = self._router.features.api.player
        return lambda: player_api.execute_media_control_command(
            command, self._player_id
        )

    @override
    async def async_set_volume_level(self, volume: float) -> None:
        """Set the volume."""
        player_api = self._router.features.api.player
        await self._async_command(
            lambda: player_api.update_player_volume(
                volume=round(volume * 100), player_id=self._player_id
            )
        )

    @override
    async def async_mute_volume(self, mute: bool) -> None:
        """Mute or unmute."""
        player_api = self._router.features.api.player
        await self._async_command(
            lambda: player_api.update_player_volume(
                mute=mute, player_id=self._player_id
            )
        )

    @override
    async def async_media_play(self) -> None:
        """Play: the box only has a play/pause toggle."""
        await self._async_command(self._control("play_pause"))

    @override
    async def async_media_pause(self) -> None:
        """Pause: the same toggle."""
        await self._async_command(self._control("play_pause"))

    @override
    async def async_media_stop(self) -> None:
        """Stop."""
        await self._async_command(self._control("stop"))

    @override
    async def async_media_next_track(self) -> None:
        """Next (channel or track)."""
        await self._async_command(self._control("next"))

    @override
    async def async_media_previous_track(self) -> None:
        """Previous (channel or track)."""
        await self._async_command(self._control("prev"))

    @override
    async def async_play_media(
        self, media_type: MediaType | str, media_id: str, **kwargs: Any
    ) -> None:
        """Open a URL on the player (stream, video, ``tv:?channel=N``...)."""
        player_api = self._router.features.api.player
        await self._async_command(
            lambda: player_api.open_media_url(media_id, self._player_id)
        )
