"""Freebox router: refresh scheduling and shared state (session in :mod:`.api`).

Host presence is pushed (:mod:`.events`), each data group is polled at its own
rate (``logic.polling``), and only changed topics are published
(``logic.pubsub``). One lock serialises requests: never a burst on the box.
Home automation lives in :mod:`.home`, optional API groups in :mod:`.features`.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from contextlib import suppress
from datetime import timedelta
import logging
import time
from typing import Any

from custom_components.freebox_home.api import FreeboxClient, HttpRequestError
from custom_components.freebox_home.const import CONNECTION_SENSORS_KEYS, DOMAIN
from custom_components.freebox_home.logic.features import (
    FEATURE_GROUPS,
    GROUP_DOWNLOADS,
    GROUP_LINE,
    GROUP_PLAYERS,
    GROUP_SETTINGS,
)
from custom_components.freebox_home.logic.nodes import as_text
from custom_components.freebox_home.logic.polling import (
    UNREACHABLE_INTERVAL,
    host_mac,
    hosts_interval,
)
from custom_components.freebox_home.logic.pubsub import (
    TOPIC_AVAILABILITY,
    TOPIC_CALLS,
    TOPIC_DISK_LIST,
    TOPIC_HOST_LIST,
    TOPIC_LAN_PORTS,
    TOPIC_STORAGE,
    TOPIC_SYSTEM,
    TOPIC_WIFI,
    PubSub,
    changed_keys,
    host_topic,
)
from custom_components.freebox_home.logic.utilities import (
    disk_device_identifier,
    error_text,
    freebox_model_name,
    node_device_identifier,
    player_device_identifier,
    safe_get,
)
from custom_components.freebox_home.logic.validation import FreeboxOptions

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .connect import (
    CONNECTION_ERRORS,
    FREEBOX_ERRORS,
    FreeboxAuthError,
    FreeboxUnreachableError,
    async_close_api,
    async_get_system_config,
    get_hosts_list_if_supported,
)
from .events import FreeboxEventListener
from .features import FreeboxFeatures
from .home import FreeboxHome

_LOGGER = logging.getLogger(__name__)

FreeboxConfigEntry = ConfigEntry["FreeboxRouter"]

Snapshot = dict[str, Any]

EVENTS_STORE_VERSION = 1
# Seconds to batch the saves of refused events (one per refusal)
EVENTS_SAVE_DELAY = 5


def events_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Store of the WebSocket events the box refused, with its firmware version."""
    return Store(hass, EVENTS_STORE_VERSION, f"{DOMAIN}.{entry_id}.events")


class FreeboxRouter:
    """State and API access for one Freebox."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        api: FreeboxClient,
        freebox_config: Mapping[str, Any],
        options: FreeboxOptions,
    ) -> None:
        """Initialise from the box system configuration."""
        self.hass = hass
        self.config_entry = entry
        self.options = options
        self._host: str = entry.data[CONF_HOST]
        self._port: int = entry.data[CONF_PORT]
        self._api = api

        model_info = freebox_config.get("model_info") or {}
        self.mac: str = freebox_config["mac"]
        self.name: str = as_text(model_info.get("pretty_name")) or "Freebox"
        self.model_id: str | None = as_text(model_info.get("name"))
        # "Freebox Ultra" rather than "Freebox v9 (r1)" when the model is known
        self.model: str = freebox_model_name(self.model_id) or self.name
        # Boxes without home automation (Pop, Revolution...) have no home API:
        # do not poll it. Missing flag (old firmware): assume it exists.
        self.has_home_automation: bool = (
            model_info.get("has_home_automation") is not False
        )
        self.hw_version: str | None = as_text(freebox_config.get("board_name"))
        self._firmware: str | None = as_text(freebox_config.get("firmware_version"))
        self._attrs: dict[str, Any] = {}

        self.supports_hosts = True
        self.supports_raid = True
        self.supports_lan_ports = True

        self.devices: dict[str, dict[str, Any]] = {}
        self.disks: dict[int, dict[str, Any]] = {}
        self.raids: dict[int, dict[str, Any]] = {}
        # Temperatures by sensor id, and their names (they vary by model)
        self.sensors_temperature: dict[str, Any] = {}
        self.temperature_names: dict[str, str] = {}
        self.sensors_connection: dict[str, Any] = {}
        # Fans by id: {"id", "name", "value" (rpm)}
        self.fans: dict[str, dict[str, Any]] = {}
        # LAN ports, and traffic (None on failure) of watched ports only: one
        # request per port.
        self.lan_ports: dict[int, dict[str, Any]] = {}
        self.lan_port_stats: dict[int, dict[str, Any] | None] = {}
        self._lan_port_watchers: Counter[int] = Counter()
        self.call_list: list[dict[str, Any]] = []
        self.wifi_enabled: bool | None = None

        # One request at a time towards the box
        self._api_lock = asyncio.Lock()
        self._background_tasks: list[asyncio.Task[None]] = []
        self._wake: dict[str, asyncio.Event] = {}
        self._failing_groups: set[str] = set()
        # Hosts of the last list; pushed ones may never be in it (guest Wi-Fi)
        self._listed_hosts: set[str] = set()
        # Monotonic time of the last pushed event, by LAN host
        self._host_event_at: dict[str, float] = {}
        self.events = FreeboxEventListener(
            api,
            self._on_lan_host_event,
            self._on_home_event,
            self._on_events_connection,
            self._save_rejected_events,
        )
        self._events_store = events_store(hass, entry.entry_id)
        # Box uptime (s) and when it was read (monotonic), for auto reboots
        self._uptime: tuple[float, float] | None = None

        self.signals = PubSub()
        self.home = FreeboxHome(
            hass,
            entry.entry_id,
            self._host,
            api,
            self._api_lock,
            self.signals,
            self,
        )
        # Optional API groups, fetched only while one of their entities is enabled
        self.features = FreeboxFeatures(
            api,
            self._api_lock,
            self.signals,
            self.wake_group,
            self.create_task,
        )
        # False while the box does not answer: every entity is unavailable.
        self.available = True
        # Device registry id of the router (parent of the other devices)
        self.device_id: str | None = None

    # -------------------------------------------------------------------- setup

    async def async_setup(self, system_config: Mapping[str, Any]) -> None:
        """Read every data set once, before the entities are created.

        A failing request is logged: its entities start empty or unknown.
        """
        await self._load_rejected_events()
        async with self._api_lock:
            await self._update_device_trackers()
            await self._update_system(system_config)
            await self._update_calls()
            await self._update_storage()
            await self._update_home()
            await self._update_wifi()
            await self._update_lan_ports()
            await self.features.async_discover()

    @callback
    def async_register_device(self) -> None:
        """Register the router device, parent (via) of the other devices."""
        device = dr.async_get(self.hass).async_get_or_create(
            config_entry_id=self.config_entry.entry_id, **self._device_fields()
        )
        self.device_id = device.id

    async def _load_rejected_events(self) -> None:
        """Restore the events the box refused, unless its firmware changed since.

        Asking for them again would cost a reconnection each, and sometimes a
        10 s wait for an answer the box never sends.
        """
        stored = await self._events_store.async_load() or {}
        rejected = stored.get("rejected")
        if stored.get("firmware") == self._firmware and isinstance(rejected, list):
            self.events.rejected.update(str(event) for event in rejected)

    @callback
    def _save_rejected_events(self) -> None:
        """Save the refused events (batched; written at the latest on stop)."""
        data = {"firmware": self._firmware, "rejected": sorted(self.events.rejected)}
        self._events_store.async_delay_save(lambda: data, EVENTS_SAVE_DELAY)

    # ------------------------------------------------------- background updates

    def start_background_updates(self) -> None:
        """Start the event listener and one polling loop per data group."""
        groups: dict[str, tuple[Callable[[], Awaitable[None]], Callable[[], Snapshot]]]
        groups = {
            "home": (self._update_home, self.home.snapshot),
            "hosts": (self._update_device_trackers, self._snapshot_hosts),
            "system": (self._poll_system, self._snapshot_system),
            "calls": (self._update_calls, self._snapshot_calls),
            "wifi": (self._update_wifi, self._snapshot_wifi),
            "lan_ports": (self._update_lan_ports, self._snapshot_lan_ports),
            "storage": (self._update_storage, self._snapshot_storage),
            GROUP_SETTINGS: (
                self.features.update_settings,
                self.features.snapshot_settings,
            ),
            GROUP_LINE: (self.features.update_line, self.features.snapshot_line),
            GROUP_DOWNLOADS: (
                self.features.update_downloads,
                self.features.snapshot_downloads,
            ),
            GROUP_PLAYERS: (
                self.features.update_players,
                self.features.snapshot_players,
            ),
        }
        for name, (update, snapshot) in groups.items():
            if name not in self.poll_intervals and name not in FEATURE_GROUPS:
                continue  # not supported by this box
            self._background_tasks.append(
                self.create_task(
                    self._poll_loop(name, update, snapshot), f"{DOMAIN} poll {name}"
                )
            )
        self._background_tasks.append(
            self.create_task(self.events.run(), f"{DOMAIN} events")
        )

    def create_task(
        self, coro: Coroutine[Any, Any, None], name: str
    ) -> asyncio.Task[None]:
        """Start a background task of the config entry (cancelled on unload)."""
        return self.config_entry.async_create_background_task(self.hass, coro, name)

    @property
    def poll_intervals(self) -> dict[str, float]:
        """Interval (s) of each supported group; home and hosts slower when pushed."""
        options = self.options
        intervals: dict[str, float] = {}
        if self.has_home_automation:
            intervals["home"] = self.home.interval(
                self.events.connected, options.poll_home_interval
            )
        intervals |= {
            "hosts": hosts_interval(
                self.events.lan_pushed, options.poll_hosts_interval
            ),
            # Faster while the box is down: the only request until it is back
            "system": (
                options.poll_system_interval
                if self.available
                else min(options.poll_system_interval, UNREACHABLE_INTERVAL)
            ),
            "calls": options.poll_calls_interval,
            "wifi": options.poll_wifi_interval,
            "storage": options.poll_storage_interval,
        }
        if self.supports_lan_ports:
            intervals["lan_ports"] = options.poll_lan_ports_interval
        # Optional groups: only while watched (otherwise their loop just waits)
        optional = {
            GROUP_SETTINGS: options.poll_settings_interval,
            GROUP_LINE: options.poll_line_interval,
            GROUP_DOWNLOADS: options.poll_downloads_interval,
            GROUP_PLAYERS: options.poll_players_interval,
        }
        for group in self.features.watched_groups:
            intervals[group] = optional[group]
        return intervals

    async def _poll_loop(
        self,
        name: str,
        update: Callable[[], Awaitable[None]],
        snapshot: Callable[[], Snapshot],
    ) -> None:
        """Run ``update`` at the group's (current) interval, or sooner when woken."""
        # Already set if the group was woken before its loop started
        wake = self._wake.setdefault(name, asyncio.Event())
        while True:
            with suppress(TimeoutError):
                # A group the box stopped supporting waits for the next reload
                async with asyncio.timeout(self.poll_intervals.get(name)):
                    await wake.wait()
            wake.clear()
            if not self.available and name != "system":
                continue  # the system group detects the return of the box
            async with self._api_lock:
                if not self.available and name != "system":
                    continue  # the box went down while this group waited
                try:  # a loop must survive any error
                    before = snapshot()
                    try:
                        await update()
                    finally:  # publish what a partial update changed
                        self.signals.publish_all(changed_keys(before, snapshot()))
                except Exception:
                    # Full trace once, then quiet until the group recovers:
                    # the home group runs every few seconds.
                    if name not in self._failing_groups:
                        self._failing_groups.add(name)
                        _LOGGER.exception("Error while polling %s", name)
                    else:
                        _LOGGER.debug("Error while polling %s", name, exc_info=True)
                else:
                    if name in self._failing_groups:
                        self._failing_groups.discard(name)
                        _LOGGER.info("Polling %s works again", name)

    def wake_group(self, name: str) -> None:
        """Poll a group now (kept until its loop starts, if not running yet)."""
        self._wake.setdefault(name, asyncio.Event()).set()

    # ------------------------------------------------------------- availability

    def _set_available(self, available: bool) -> None:
        """Record whether the box answers; every entity follows it."""
        if available == self.available:
            return
        self.available = available
        self.signals.publish(TOPIC_AVAILABILITY)

    def check_reachable(self, err: Exception) -> None:
        """After a request without answer, check now whether the box is down.

        If it is, its entities go unavailable and only the system group polls.
        """
        if self.available and isinstance(err, CONNECTION_ERRORS):
            self.wake_group("system")

    async def _poll_system(self) -> None:
        """System data; also tells whether the box is reachable at all."""
        try:
            system_config = await async_get_system_config(self._api)
        except FreeboxAuthError as err:
            if self.available:
                _LOGGER.error("%s: reauthentication needed", error_text(err))
            self._set_available(False)
            self.config_entry.async_start_reauth(self.hass)
            return
        except FreeboxUnreachableError as err:
            if self.available:
                _LOGGER.warning("%s", error_text(err))
            self._set_available(False)
            return
        await self._update_system(system_config)
        if not self.available:
            _LOGGER.info("Freebox %s reachable again", self._host)
            # First: entities read it when the return of the box is published
            self.features.retry_unsupported()
            self._set_available(True)
            # Everything may have changed while the box was unreachable.
            for name in self._wake:
                if name != "system":
                    self.wake_group(name)

    # ------------------------------------------------------------ pushed events

    def _on_events_connection(self, connected: bool) -> None:
        """WebSocket up or down: resync (events may be missed, intervals change)."""
        self.home.on_events_connection(connected)
        self.wake_group("hosts")
        self.wake_group("home")

    def _on_lan_host_event(self, event: str, host: Any) -> None:
        """A LAN host address became reachable or unreachable."""
        mac = host_mac(host)
        if mac is None or mac == self.mac:
            self.wake_group("hosts")
            return
        # The event is about one address: a host losing an IPv6 privacy
        # address may still be reachable. Trust the host's own flag.
        active = host.get("active")
        if not isinstance(active, bool):
            active = not event.endswith("unreachable")
        is_new = mac not in self.devices
        self._host_event_at[mac] = time.monotonic()
        self.devices[mac] = {**self.devices.get(mac, {}), **host, "active": active}
        self.signals.publish(host_topic(mac), *((TOPIC_HOST_LIST,) if is_new else ()))

    def _on_home_event(self, event: str, result: Any) -> None:
        """A home event: the home part refreshes what it names."""
        self.home.on_event(event, result)

    @property
    def home_pushed(self) -> bool:
        """True while the box pushes home automation events."""
        return self.home.pushed(self.events.connected)

    # -------------------------------------------------------------- polled data

    async def _update_device_trackers(self) -> None:
        """Refresh LAN hosts plus a synthetic router entry.

        Bridge mode: only the router entry, not retried until the next reload.
        """
        hosts: list[dict[str, Any]] = []
        requested = time.monotonic()
        if self.supports_hosts:
            try:
                self.supports_hosts, hosts = await get_hosts_list_if_supported(
                    self._api
                )
            except FREEBOX_ERRORS as err:
                _LOGGER.warning(
                    "Error fetching hosts list for %s: %s", self._host, error_text(err)
                )
                self.check_reachable(err)

        listed: set[str] = set()
        for host in hosts:
            mac = safe_get(host, "l2ident", "id")
            if not mac:
                continue
            listed.add(mac)
            # A host pushed while the list was being fetched is fresher than it.
            if self._host_event_at.get(mac, 0) <= requested:
                self.devices[mac] = host
        if listed:  # nothing listed: request failed or bridge mode
            # Forgotten by the box: no longer connected, its device can be deleted
            for mac in self._listed_hosts - listed:
                if self._host_event_at.get(mac, 0) <= requested:
                    self.devices.pop(mac, None)
            self._listed_hosts = listed

        self.devices[self.mac] = {
            "primary_name": self.name,
            "l2ident": {"id": self.mac},
            "vendor_name": "Freebox SAS",
            "host_type": "router",
            "active": True,
            "attrs": self._attrs,
        }

    async def _update_system(self, system_config: Mapping[str, Any]) -> None:
        """Refresh temperatures, fans, firmware, connection and router attributes."""
        self._read_sensors(system_config)
        if isinstance(uptime_val := system_config.get("uptime_val"), int | float):
            self._uptime = (float(uptime_val), time.monotonic())
        self._follow_firmware(as_text(system_config.get("firmware_version")))
        await self._update_connection(system_config)

    def _read_sensors(self, system_config: Mapping[str, Any]) -> None:
        """Temperatures and fan speeds; ids and names vary between models."""
        for sensor in system_config.get("sensors") or []:
            if "id" in sensor:
                sensor_id = str(sensor["id"])
                self.sensors_temperature[sensor_id] = sensor.get("value")
                self.temperature_names[sensor_id] = str(sensor.get("name") or sensor_id)
        for fan in system_config.get("fans") or []:
            if "id" in fan:
                self.fans[str(fan["id"])] = dict(fan)

    def _follow_firmware(self, firmware: str | None) -> None:
        """A firmware update reboots the box: follow it without a reload."""
        if firmware is None or firmware == self._firmware:
            return
        self._firmware = firmware
        if self.device_id is not None:
            dr.async_get(self.hass).async_update_device(
                self.device_id, sw_version=firmware
            )
        if self.events.rejected:
            # The new firmware may support them: ask at the next connection.
            self.events.rejected.clear()
            self._save_rejected_events()

    async def _update_connection(self, system_config: Mapping[str, Any]) -> None:
        """Connection rates and state, and the router attributes built from them."""
        try:
            connection = await self._api.connection.get_status()
        except FREEBOX_ERRORS as err:
            _LOGGER.warning(
                "Error fetching connection data for %s: %s", self._host, error_text(err)
            )
            return
        if not connection:
            return
        self.features.media = connection.get("media")
        for key in CONNECTION_SENSORS_KEYS:
            self.sensors_connection[key] = connection.get(key)
        uptime = system_config.get("uptime_val")
        self._attrs = {
            # None when unknown: shown as such in the user's language
            "IPv4": connection.get("ipv4"),
            "IPv6": connection.get("ipv6"),
            "connection_type": connection.get("media"),
            # Boot time, to the minute: read a few milliseconds apart at
            # each poll, it must not look like a change.
            "uptime": (
                (dt_util.utcnow() - timedelta(seconds=uptime)).replace(
                    second=0, microsecond=0
                )
                if isinstance(uptime, int | float)
                else None
            ),
            "firmware_version": self._firmware,
            "serial": system_config.get("serial"),
        }
        if self.mac in self.devices:
            self.devices[self.mac]["attrs"] = self._attrs

    async def _update_calls(self) -> None:
        """Refresh the call log."""
        try:
            self.call_list = await self._api.call.get_calls_log() or []
        except FREEBOX_ERRORS as err:
            _LOGGER.warning(
                "Error fetching call log for %s: %s", self._host, error_text(err)
            )
            self.check_reachable(err)

    async def _update_storage(self) -> None:
        """Refresh disks and RAID arrays."""
        try:
            disks = await self._api.storage.get_disks() or []
            self.disks = {disk["id"]: disk for disk in disks}
        except FREEBOX_ERRORS as err:
            _LOGGER.warning(
                "Error fetching disks for %s: %s", self._host, error_text(err)
            )
            self.check_reachable(err)

        if self.supports_raid:
            try:
                raids = await self._api.storage.get_raids() or []
                self.raids = {raid["id"]: raid for raid in raids}
            except HttpRequestError as err:
                if "unknown function" in str(err).lower():
                    _LOGGER.info("RAID not supported on this Freebox model")
                    self.supports_raid = False
                else:
                    _LOGGER.warning("Error fetching RAID data: %s", error_text(err))
            except FREEBOX_ERRORS as err:
                _LOGGER.warning("Error fetching RAID data: %s", error_text(err))

    async def _update_lan_ports(self) -> None:
        """Refresh LAN switch ports, then the traffic of the watched ones.

        An API error before any success means unsupported until the next reload.
        """
        if not self.supports_lan_ports:
            return
        try:
            ports = await self._api.switch.get_status() or []
        except HttpRequestError as err:
            if not self.lan_ports:
                _LOGGER.info(
                    "LAN ports not available on this Freebox: %s", error_text(err)
                )
                self.supports_lan_ports = False
            else:
                _LOGGER.warning(
                    "Error fetching LAN ports for %s: %s", self._host, error_text(err)
                )
            return
        except FREEBOX_ERRORS as err:
            _LOGGER.warning(
                "Error fetching LAN ports for %s: %s", self._host, error_text(err)
            )
            self.check_reachable(err)
            return
        self.lan_ports = {port["id"]: dict(port) for port in ports if "id" in port}
        present_port_ids = set(self.lan_ports)
        self.lan_port_stats = {
            port_id: stats
            for port_id, stats in self.lan_port_stats.items()
            if port_id in present_port_ids
        }

        # One request per port, one after the other: never a burst.
        for port_id in sorted(self.lan_ports):
            if not self._lan_port_watchers[port_id]:
                self.lan_port_stats.pop(port_id, None)
                continue
            try:
                self.lan_port_stats[port_id] = dict(
                    await self._api.switch.get_port_stats(port_id) or {}
                )
            except FREEBOX_ERRORS as err:
                _LOGGER.debug(
                    "Error fetching traffic of LAN port %s: %s",
                    port_id,
                    error_text(err),
                )
                self.lan_port_stats[port_id] = None

    @callback
    def watch_lan_port_stats(self, port_id: int) -> Callable[[], None]:
        """Fetch the traffic of a LAN port from now on; returns the release."""
        self._lan_port_watchers[port_id] += 1
        if self._lan_port_watchers[port_id] == 1:
            self.wake_group("lan_ports")  # first values now, not at the next poll

        @callback
        def _release() -> None:
            self._lan_port_watchers[port_id] -= 1

        return _release

    async def _update_home(self) -> None:
        """Refresh the home automation nodes (boxes that have them)."""
        if self.has_home_automation:
            await self.home.async_update()

    async def _update_wifi(self) -> None:
        """Refresh the global Wi-Fi state."""
        try:
            config = await self._api.wifi.get_global_config()
        except FREEBOX_ERRORS as err:
            _LOGGER.warning(
                "Error fetching Wi-Fi state for %s: %s", self._host, error_text(err)
            )
            self.check_reachable(err)
            return
        self.wifi_enabled = bool((config or {}).get("enabled"))

    # ---------------------------------------------------------------- snapshots
    # Keys are topics; values are compared to find what changed.

    def _snapshot_hosts(self) -> Snapshot:
        snapshot: Snapshot = {
            host_topic(mac): dict(host) for mac, host in self.devices.items()
        }
        snapshot[TOPIC_HOST_LIST] = frozenset(self.devices)
        return snapshot

    def _snapshot_system(self) -> Snapshot:
        return {
            TOPIC_SYSTEM: (
                dict(self.sensors_temperature),
                dict(self.sensors_connection),
                {fan_id: fan.get("value") for fan_id, fan in self.fans.items()},
            ),
            host_topic(self.mac): dict(self._attrs),
        }

    def _snapshot_calls(self) -> Snapshot:
        return {TOPIC_CALLS: list(self.call_list)}

    def _snapshot_wifi(self) -> Snapshot:
        return {TOPIC_WIFI: self.wifi_enabled}

    def _snapshot_lan_ports(self) -> Snapshot:
        return {TOPIC_LAN_PORTS: (dict(self.lan_ports), dict(self.lan_port_stats))}

    def _snapshot_storage(self) -> Snapshot:
        return {
            TOPIC_STORAGE: (dict(self.disks), dict(self.raids)),
            TOPIC_DISK_LIST: frozenset(
                (disk_id, partition.get("id"))
                for disk_id, disk in self.disks.items()
                for partition in disk.get("partitions") or []
            ),
        }

    # ------------------------------------------------------------------ actions

    async def reboot(self) -> None:
        """Reboot the Freebox."""
        _LOGGER.info("Rebooting Freebox %s", self._host)
        async with self._api_lock:
            await self._api.system.reboot()

    async def async_mark_calls_as_read(self) -> None:
        """Mark every call of the log as read (missed calls back to 0)."""
        async with self._api_lock:
            await self._api.call.mark_calls_log_as_read()
        self.call_list = [{**call, "new": False} for call in self.call_list]
        self.signals.publish(TOPIC_CALLS)
        # Confirm with the box's own log
        self.wake_group("calls")

    async def set_wifi_enabled(self, enabled: bool) -> None:
        """Switch the Wi-Fi on or off."""
        async with self._api_lock:
            await self._api.wifi.set_global_config({"enabled": enabled})
        self.wifi_enabled = enabled
        self.signals.publish(TOPIC_WIFI)
        # Confirm with the box's own state
        self.wake_group("wifi")

    async def close(self) -> None:
        """Cancel and await background work, then close the API session.

        Awaiting keeps a task blocked on the lock from resuming on a closed session.
        """
        tasks = [*self._background_tasks, *self.home.take_tasks()]
        self._background_tasks.clear()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.features.async_close()
        await async_close_api(self._api)

    # ---------------------------------------------------- device and properties

    @property
    def uptime(self) -> float | None:
        """Seconds since the box booted, None when unknown."""
        if self._uptime is None:
            return None
        uptime, read_at = self._uptime
        return uptime + time.monotonic() - read_at

    def reports_device(self, device: dr.DeviceEntry) -> bool:
        """True when ``device`` is the router or still reported (else stale)."""
        identifiers = {
            ident for domain, ident in device.identifiers if domain == DOMAIN
        }
        live = {
            self.mac,
            *(node_device_identifier(self.mac, i) for i in self.home.present_node_ids),
            *(disk_device_identifier(self.mac, i) for i in self.disks),
            *(player_device_identifier(self.mac, i) for i in self.features.players),
        }
        if identifiers & live:
            return True
        hosts = {mac.lower() for mac in self.devices}
        return any(
            kind == dr.CONNECTION_NETWORK_MAC and mac.lower() in hosts
            for kind, mac in device.connections
        )

    def _device_fields(self) -> dict[str, Any]:
        """Device registry fields of the router (DeviceInfo must not be unpacked)."""
        return {
            "configuration_url": f"https://{self._host}:{self._port}/",
            "connections": {(CONNECTION_NETWORK_MAC, self.mac)},
            "identifiers": {(DOMAIN, self.mac)},
            "manufacturer": "Freebox SAS",
            "model": self.model,
            "model_id": self.model_id,
            "name": self.name,
            "sw_version": self._firmware,
            "hw_version": self.hw_version,
        }

    @property
    def device_info(self) -> DeviceInfo:
        """Device registry entry of the router."""
        return DeviceInfo(**self._device_fields())

    @property
    def sensors(self) -> dict[str, Any]:
        """Temperature and connection sensor values, by key."""
        return {**self.sensors_temperature, **self.sensors_connection}
