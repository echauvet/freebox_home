"""Optional API groups of the box, fetched only while watched.

Settings (shares, DMZ, UPnP, LCD, 4G...), Wi-Fi BSS, parental filters, port
forwards, line details, downloads and Freebox Players. Their entities are
disabled by default: each enabled entity watches its key, and a group sends
no request while nothing watches it. Lists (BSS, filters, forwards, players)
are read once at startup to create the entities.

A request refused by the API (unknown function, missing permission) marks
its key unsupported until the next reload: it is not asked again.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable, Coroutine, Mapping
import logging
from typing import Any

import aiohttp
from freebox_api import Freepybox
from freebox_api.exceptions import AuthorizationError, HttpRequestError

from .logic.features import (
    DOWNLOADS_KEY,
    GROUP_DOWNLOADS,
    LINE_KEY,
    SETTING_KEYS,
    feature_group,
    ftth_values,
    parental_payload,
    player_key,
    player_power,
    xdsl_values,
)
from .logic.pubsub import (
    TOPIC_DOWNLOADS,
    TOPIC_LINE,
    TOPIC_SETTINGS,
    PubSub,
    player_topic,
)
from .logic.utilities import error_text

_LOGGER = logging.getLogger(__name__)

# The box did not answer properly, including a refused login (see
# logic.utilities.is_token_refused)
FREEBOX_ERRORS: tuple[type[Exception], ...] = (
    AuthorizationError,
    HttpRequestError,
    aiohttp.ClientError,
    asyncio.TimeoutError,
)

# How long the phones ring when asked to (seconds)
RING_DURATION = 10

Snapshot = dict[str, Any]
Getter = Callable[[], Awaitable[Any]]
Setter = Callable[[dict[str, Any]], Awaitable[Any]]


def _setting_calls(api: Freepybox, key: str) -> tuple[Getter, Setter]:
    """``(get, put)`` of a setting."""
    calls: dict[str, tuple[Getter, Setter]] = {
        "wifi_planning": (api.wifi.get_wifi_planning, api.wifi.set_wifi_planning),
        "dmz": (api.fw.get_dmz_configuration, api.fw.set_dmz_configuration),
        "upnpigd": (api.upnpigd.get_configuration, api.upnpigd.update_configuration),
        "samba": (
            api.netshare.get_samba_configuration,
            api.netshare.set_samba_configuration,
        ),
        "afp": (
            api.netshare.get_afp_configuration,
            api.netshare.set_afp_configuration,
        ),
        "ftp": (api.ftp.get_ftp_configuration, api.ftp.set_ftp_configuration),
        "upnpav": (api.upnpav.get_configuration, api.upnpav.set_configuration),
        "airmedia": (
            api.airmedia.get_airmedia_configuration,
            api.airmedia.set_airmedia_configuration,
        ),
        "lcd": (api.lcd.get_configuration, api.lcd.set_configuration),
        "lte": (api.connection.get_lte_config, api.connection.set_lte_config),
    }
    return calls[key]


def _by_id(items: Any, key: str = "id") -> dict[Any, dict[str, Any]]:
    """List of objects keyed by ``key``; anything else gives an empty dict."""
    if not isinstance(items, list):
        return {}
    return {
        item[key]: dict(item)
        for item in items
        if isinstance(item, Mapping) and key in item
    }


class FreeboxFeatures:
    """Data and commands of the optional API groups of one box."""

    def __init__(
        self,
        api: Freepybox,
        lock: asyncio.Lock,
        signals: PubSub,
        wake: Callable[[str], None],
        create_task: Callable[[Coroutine[Any, Any, None], str], asyncio.Task[None]],
    ) -> None:
        """Share the router's API, request lock, topics and group wake-up."""
        self._api = api
        self._lock = lock
        self._signals = signals
        self._wake = wake
        self._create_task = create_task
        self._watchers: Counter[str] = Counter()
        self.unsupported: set[str] = set()
        self.tasks: set[asyncio.Task[None]] = set()

        self.settings: dict[str, dict[str, Any]] = {}
        self.bss: dict[str, dict[str, Any]] = {}
        self.ap_names: dict[Any, str] = {}
        self.parental: dict[int, dict[str, Any]] = {}
        self.redirs: dict[int, dict[str, Any]] = {}
        # Connection medium ("xdsl", "ftth"...), set by the system poll
        self.media: str | None = None
        self.line: dict[str, Any] = {}
        self.downloads: dict[str, Any] | None = None
        self.players: dict[int, dict[str, Any]] = {}
        self.player_status: dict[int, dict[str, Any] | None] = {}
        self.player_volume: dict[int, dict[str, Any] | None] = {}

    @property
    def api(self) -> Freepybox:
        """API client, for commands passed to :meth:`async_player_command`."""
        return self._api

    # ---------------------------------------------------------------- watching

    def watch(self, key: str) -> Callable[[], None]:
        """Fetch ``key`` from now on (first values at once); returns the release."""
        self._watchers[key] += 1
        if self._watchers[key] == 1 and (group := feature_group(key)):
            self._wake(group)

        def _release() -> None:
            self._watchers[key] -= 1

        return _release

    def watched(self, key: str) -> bool:
        """True while an entity watches ``key`` and the box supports it."""
        return self._watchers[key] > 0 and key not in self.unsupported

    @property
    def watched_groups(self) -> set[str]:
        """Groups with at least one watched key."""
        return {
            group
            for key, count in self._watchers.items()
            if count > 0 and key not in self.unsupported
            if (group := feature_group(key))
        }

    async def _call(self, key: str, request: Getter) -> Any:
        """Run one request; None on error, ``key`` unsupported if the API refuses."""
        try:
            return await request()
        except HttpRequestError as err:
            if key not in self.unsupported:
                self.unsupported.add(key)
                _LOGGER.info("Freebox %s not available: %s", key, error_text(err))
        except FREEBOX_ERRORS as err:
            _LOGGER.debug("Error fetching Freebox %s: %s", key, error_text(err))
        return None

    # ----------------------------------------------------------------- updates
    # Called by the router's poll loops, request lock held.

    async def async_discover(self) -> None:
        """Read the lists once, so that their entities can be created."""
        self.bss = _by_id(await self._call("bss", self._api.wifi.get_bss))
        if self.bss:
            aps = _by_id(await self._call("wifi_ap", self._api.wifi.get_ap_list))
            self.ap_names = {
                ap_id: str(ap.get("name") or ap_id) for ap_id, ap in aps.items()
            }
        self.parental = _by_id(
            await self._call("parental", self._api.parental.get_parental_filters)
        )
        self.redirs = _by_id(
            await self._call(
                "redirs", self._api.fw.get_all_port_forwarding_configuration
            )
        )
        self.players = _by_id(await self._call("players", self._api.player.get_players))

    async def update_settings(self) -> None:
        """Watched settings and lists."""
        for key in SETTING_KEYS:
            if self.watched(key):
                await self._fetch_setting(key)
        if self.watched("bss"):
            await self._fetch_list("bss")
        if self.watched("parental"):
            await self._fetch_list("parental")
        if self.watched("redirs"):
            await self._fetch_list("redirs")

    async def _fetch_setting(self, key: str) -> None:
        data = await self._call(key, _setting_calls(self._api, key)[0])
        if isinstance(data, Mapping):
            self.settings[key] = dict(data)

    async def _fetch_list(self, key: str) -> None:
        request: Getter = {
            "bss": self._api.wifi.get_bss,
            "parental": self._api.parental.get_parental_filters,
            "redirs": self._api.fw.get_all_port_forwarding_configuration,
        }[key]
        items = await self._call(key, request)
        if isinstance(items, list):
            setattr(self, key, _by_id(items))

    def snapshot_settings(self) -> Snapshot:
        """Settings and lists, for change detection."""
        return {
            TOPIC_SETTINGS: (
                {key: dict(value) for key, value in self.settings.items()},
                dict(self.bss),
                dict(self.parental),
                dict(self.redirs),
                frozenset(self.unsupported),  # entities become unavailable
            )
        }

    async def update_line(self) -> None:
        """XDSL or FTTH details, depending on the connection medium."""
        if not self.watched(LINE_KEY):
            return
        if self.media == "xdsl":
            self.line = xdsl_values(
                await self._call(LINE_KEY, self._api.connection.get_xdsl)
            )
        elif self.media == "ftth":
            self.line = ftth_values(
                await self._call(LINE_KEY, self._api.connection.get_ftth)
            )

    def snapshot_line(self) -> Snapshot:
        """Line values."""
        return {TOPIC_LINE: (dict(self.line), LINE_KEY in self.unsupported)}

    async def update_downloads(self) -> None:
        """Download manager statistics."""
        if self.watched(DOWNLOADS_KEY):
            stats = await self._call(
                DOWNLOADS_KEY, self._api.download.get_download_stats
            )
            self.downloads = dict(stats) if isinstance(stats, Mapping) else None

    def snapshot_downloads(self) -> Snapshot:
        """Download statistics."""
        return {
            TOPIC_DOWNLOADS: (
                dict(self.downloads or {}),
                DOWNLOADS_KEY in self.unsupported,
            )
        }

    async def update_players(self) -> None:
        """Player list, then the status and volume of the watched players."""
        watched = [i for i in self.players if self.watched(player_key(i))]
        if not watched:
            return
        players = await self._call("players", self._api.player.get_players)
        if isinstance(players, list):
            self.players = _by_id(players)
        for player_id in watched:
            await self._fetch_player(player_id)

    async def _fetch_player(self, player_id: int) -> None:
        """Status, plus the volume while it runs (refused in standby)."""
        player = self.players.get(player_id) or {}
        if player.get("reachable") is False:
            self.player_status[player_id] = self.player_volume[player_id] = None
            return
        status: dict[str, Any] | None
        volume: dict[str, Any] | None = None
        try:
            status = await self._api.player.get_player_status(player_id)
            if player_power(status):
                volume = await self._api.player.get_player_volume(player_id)
        except FREEBOX_ERRORS as err:
            _LOGGER.debug(
                "Error fetching Freebox Player %s: %s", player_id, error_text(err)
            )
            status = volume = None
        self.player_status[player_id] = dict(status) if status else None
        self.player_volume[player_id] = dict(volume) if volume else None

    def snapshot_players(self) -> Snapshot:
        """One topic per player."""
        return {
            player_topic(player_id): (
                dict(player),
                self.player_status.get(player_id),
                self.player_volume.get(player_id),
            )
            for player_id, player in self.players.items()
        }

    # ---------------------------------------------------------------- commands
    # Each takes the request lock, then reads the changed data back.

    async def async_set_setting(self, key: str, data: dict[str, Any]) -> None:
        """Change fields of a setting."""
        async with self._lock:
            await _setting_calls(self._api, key)[1](data)
            self.settings[key] = {**self.settings.get(key, {}), **data}
            await self._fetch_setting(key)
        self._signals.publish(TOPIC_SETTINGS)

    async def async_set_bss_enabled(self, bss_id: str, enabled: bool) -> None:
        """Turn one Wi-Fi network (BSS) on or off."""
        async with self._lock:
            await self._api.wifi.edit_wifi_bss(
                bss_id, {"bss_params": {"enabled": enabled}}
            )
            await self._fetch_list("bss")
        self._signals.publish(TOPIC_SETTINGS)

    async def async_start_wps(self, bss_id: str) -> None:
        """Start a WPS session on one Wi-Fi network."""
        async with self._lock:
            await self._api.wifi.start_wps_session({"bssid": bss_id})

    async def async_set_parental(self, filter_id: int, allow: bool) -> None:
        """Allow or deny Internet access through a parental filter."""
        payload = parental_payload(self.parental.get(filter_id) or {}, allow)
        async with self._lock:
            await self._api.parental.edit_parental_filter(filter_id, payload)
            await self._fetch_list("parental")
        self._signals.publish(TOPIC_SETTINGS)

    async def async_set_redir(self, redir_id: int, enabled: bool) -> None:
        """Turn a port forward on or off."""
        async with self._lock:
            await self._api.fw.edit_port_forwarding_configuration(
                redir_id, {"enabled": enabled}
            )
            await self._fetch_list("redirs")
        self._signals.publish(TOPIC_SETTINGS)

    async def async_wake_on_lan(self, mac: str) -> None:
        """Send a Wake-on-LAN packet to a LAN host."""
        async with self._lock:
            await self._api.lan.wake_lan_host({"mac": mac, "password": ""})

    async def async_ring(self, dect: bool) -> None:
        """Ring the DECT handsets (``dect``) or the analog phone for a while."""
        api = self._api.phone
        start: Getter
        stop: Getter
        start, stop = (
            (api.start_dect_page, api.stop_dect_page)
            if dect
            else (api.start_fxs_ring, api.stop_fxs_ring)
        )
        async with self._lock:
            await start()  # type: ignore[no-untyped-call]  # untyped upstream

        async def _stop_later() -> None:
            await asyncio.sleep(RING_DURATION)
            async with self._lock:
                try:
                    await stop()  # type: ignore[no-untyped-call]
                except FREEBOX_ERRORS as err:
                    _LOGGER.debug("Error stopping the phone ring: %s", error_text(err))

        task = self._create_task(_stop_later(), "freebox_home stop ring")
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def async_set_throttling(self, mode: str) -> None:
        """Download speed mode (normal, slow, hibernate, schedule)."""
        access = self._api._access  # noqa: SLF001 - no upstream method
        async with self._lock:
            await access.put("downloads/throttling", {"throttling": mode})
            stats = await self._call(
                DOWNLOADS_KEY, self._api.download.get_download_stats
            )
            if isinstance(stats, Mapping):
                self.downloads = dict(stats)
        self._signals.publish(TOPIC_DOWNLOADS)

    async def async_add_download(self, url: str) -> None:
        """Add a download task from a URL (HTTP, FTP, magnet...)."""
        async with self._lock:
            await self._api.download.add_download_task_from_url(url)
        self._wake(GROUP_DOWNLOADS)

    async def async_player_command(
        self, player_id: int, request: Callable[[], Awaitable[Any]]
    ) -> None:
        """Send a command to a player, then read its state back."""
        async with self._lock:
            await request()
            await self._fetch_player(player_id)
        self._signals.publish(player_topic(player_id))
