"""Freebox router: API access, refresh scheduling and shared state.

:meth:`FreeboxRouter.async_setup` reads everything from the box once, at
startup. Entities read their state from :class:`FreeboxRouter` and subscribe
to the topics they depend on (:mod:`.logic.pubsub`): after each update the router
publishes only the topics whose data changed.

After startup, nothing refreshes "everything" (see :mod:`.logic.polling`):

* the box pushes LAN host presence over its WebSocket (:mod:`.events`);
* each data group is polled at its own rate (alarm sensors every few
  seconds, disks every half hour...), one group at a time;
* after a command, :meth:`FreeboxRouter.start_fast_refresh` follows the
  affected home node for a short time.

All requests go through one lock, so the box never gets a burst.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable, Mapping
from contextlib import suppress
from datetime import timedelta
import logging
from pathlib import Path
import shutil
import socket
import time
from typing import Any

from freebox_api import Freepybox
from freebox_api.exceptions import AuthorizationError, HttpRequestError

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util, slugify

from .const import (
    API_VERSION,
    APP_DESC,
    CONNECTION_SENSORS_KEYS,
    DOMAIN,
    FAST_REFRESH_NO_CHANGE_TIMEOUT,
    STORAGE_KEY,
    STORAGE_VERSION,
    TOKEN_DIR_MODE,
    TOKEN_FILE_MODE,
    FreeboxHomeCategory,
)
from .events import FreeboxEventListener
from .features import FREEBOX_ERRORS, FreeboxFeatures
from .logic.fast_refresh import FastRefreshTracker
from .logic.features import (
    FEATURE_GROUPS,
    GROUP_DOWNLOADS,
    GROUP_LINE,
    GROUP_PLAYERS,
    GROUP_SETTINGS,
)
from .logic.health import IoHealth, may_auto_reboot
from .logic.nodes import as_text, is_io_homecontrol, node_label, node_signature
from .logic.polling import (
    ALARM_CATEGORIES,
    ALARM_DETAIL_INTERVAL,
    HOME_VALUE_EVENT,
    event_node_id,
    home_interval,
    host_mac,
    hosts_interval,
)
from .logic.pubsub import (
    TOPIC_AVAILABILITY,
    TOPIC_CALLS,
    TOPIC_DISK_LIST,
    TOPIC_HOST_LIST,
    TOPIC_LAN_PORTS,
    TOPIC_NODE_LIST,
    TOPIC_STORAGE,
    TOPIC_SYSTEM,
    TOPIC_WIFI,
    PubSub,
    changed_keys,
    host_topic,
    node_topic,
)
from .logic.utilities import (
    api_error_code,
    disk_device_identifier,
    error_text,
    freebox_model_name,
    is_token_refused,
    node_device_identifier,
    player_device_identifier,
    safe_get,
)
from .logic.validation import FreeboxOptions

_LOGGER = logging.getLogger(__name__)

FreeboxConfigEntry = ConfigEntry["FreeboxRouter"]

Snapshot = dict[str, Any]


# Bound on the logout sent when closing: the box may be the reason we close.
LOGOUT_TIMEOUT = 5


class FreeboxUnreachableError(HomeAssistantError):
    """The box does not answer (or the session is closed)."""


class FreeboxAuthError(FreeboxUnreachableError):
    """The box refuses the application token (revoked in Freebox OS)."""


async def async_get_system_config(api: Freepybox) -> Mapping[str, Any]:
    """System configuration of the box, checked to identify it (``mac``).

    Raises:
        FreeboxAuthError: the application token is refused.
        FreeboxUnreachableError: the box does not answer, refuses the login for
            another reason (rate limit...), or answers garbage.
    """
    try:
        config = await api.system.get_config()
    except AuthorizationError as err:
        if is_token_refused(err):
            raise FreeboxAuthError(
                f"Freebox refused the application token: {error_text(err)}"
            ) from err
        raise FreeboxUnreachableError(
            f"Freebox login failed: {error_text(err)}"
        ) from err
    except FREEBOX_ERRORS as err:
        raise FreeboxUnreachableError(
            f"Error communicating with Freebox: {error_text(err)}"
        ) from err
    except (KeyError, ValueError) as err:
        # Malformed JSON, or a reply without "success"
        raise FreeboxUnreachableError(
            f"Unexpected answer from Freebox: {err!r}"
        ) from err
    if not isinstance(config, Mapping) or not config.get("mac"):
        raise FreeboxUnreachableError("Unexpected answer from Freebox (no system data)")
    return config


async def get_hosts_list_if_supported(
    fbx_api: Freepybox,
) -> tuple[bool, list[dict[str, Any]]]:
    """Return ``(supported, hosts)``.

    A box in bridge mode refuses the LAN hosts request with ``error_code``
    ``nodev``: report it as unsupported instead of failing.

    Raises:
        HttpRequestError: for any other API error.
    """
    try:
        hosts = await fbx_api.lan.get_hosts_list()
    except HttpRequestError as err:
        if api_error_code(err) == "nodev":
            _LOGGER.warning("Hosts list not supported (bridge mode?)")
            return False, []
        raise
    return True, hosts or []


def _secure_token_storage(token_file: Path) -> None:
    """Restrict the token folder and file to the owner (runs in the executor)."""
    with suppress(OSError):
        token_file.parent.chmod(TOKEN_DIR_MODE)
    if token_file.exists():
        try:
            token_file.chmod(TOKEN_FILE_MODE)
        except OSError as err:
            _LOGGER.warning(
                "Could not restrict permissions of %s: %s", token_file, error_text(err)
            )


def token_path(hass: HomeAssistant, host: str) -> Path:
    """Application token file of ``host``, in ``.storage/freebox_home/``."""
    return (
        Path(Store(hass, STORAGE_VERSION, STORAGE_KEY).path) / f"{slugify(host)}.conf"
    )


async def get_api(
    hass: HomeAssistant, host: str, registration_name: str | None = None
) -> Freepybox:
    """Create the Freepybox client of ``host`` (not opened yet).

    ``registration_name`` is the name shown for the application in Freebox
    OS; it defaults to the host name of this machine. It is descriptive only:
    a saved token stays valid when it changes.
    """
    token_file = token_path(hass, host)
    await hass.async_add_executor_job(
        lambda: token_file.parent.mkdir(
            mode=TOKEN_DIR_MODE, parents=True, exist_ok=True
        )
    )
    app_desc = {**APP_DESC, "device_name": registration_name or socket.gethostname()}
    return Freepybox(app_desc, token_file, API_VERSION)


async def async_remove_token(hass: HomeAssistant, host: str) -> None:
    """Delete the application token of ``host`` (refused by the box)."""
    await hass.async_add_executor_job(token_path(hass, host).unlink, True)


async def async_copy_token(hass: HomeAssistant, old_host: str, new_host: str) -> None:
    """Reuse the application token of ``old_host`` for ``new_host`` (same box).

    Nothing is copied when there is no token, or one already exists.
    """
    source, target = token_path(hass, old_host), token_path(hass, new_host)

    def _copy() -> None:
        if source.exists() and not target.exists():
            shutil.copy2(source, target)

    await hass.async_add_executor_job(_copy)


async def async_close_api(api: Freepybox) -> None:
    """Log out and close the HTTP session, whatever the state of the box.

    ``Freepybox.close()`` logs out first and leaves the session open when the
    box does not answer (or when the API was never fully opened): use this
    instead. The logout is only sent for an open session, and bounded.
    """
    access = getattr(api, "_access", None)
    if access is not None and access.session_token:
        with suppress(Exception):  # the session is closed below anyway
            async with asyncio.timeout(LOGOUT_TIMEOUT):
                await access.post("login/logout")
    session = getattr(api, "_session", None)
    if session is not None and not session.closed:
        await session.close()


async def async_secure_token(hass: HomeAssistant, api: Freepybox) -> None:
    """Make sure the application token of ``api`` is readable by its owner only."""
    await hass.async_add_executor_job(_secure_token_storage, Path(api.token_file))


class FreeboxRouter:
    """State and API access for one Freebox."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        api: Freepybox,
        freebox_config: Mapping[str, Any],
        options: FreeboxOptions,
    ) -> None:
        """Initialise from the system configuration returned by the box."""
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
        self._sw_v: str | None = as_text(freebox_config.get("firmware_version"))
        self._attrs: dict[str, Any] = {}

        self.supports_hosts = True
        self.supports_raid = True
        self.supports_lan_ports = True
        self.home_granted = False

        self.devices: dict[str, dict[str, Any]] = {}
        self.disks: dict[int, dict[str, Any]] = {}
        self.raids: dict[int, dict[str, Any]] = {}
        self.home_nodes: dict[int, dict[str, Any]] = {}
        # Ids returned by the last successful home nodes request. A node that
        # disappears keeps its last data (entities must not crash) but its
        # entities become unavailable.
        self.present_node_ids: set[int] = set()
        # Temperatures by sensor id, and their names (they vary by model)
        self.sensors_temperature: dict[str, Any] = {}
        self.temperature_names: dict[str, str] = {}
        self.sensors_connection: dict[str, Any] = {}
        # Fans by id: {"id", "name", "value" (rpm)}
        self.fans: dict[str, dict[str, Any]] = {}
        # LAN switch ports by id, and the traffic of the watched ones (None
        # when the request failed). Traffic needs one request per port: it is
        # only fetched for ports with an enabled traffic sensor.
        self.lan_ports: dict[int, dict[str, Any]] = {}
        self.lan_port_stats: dict[int, dict[str, Any] | None] = {}
        self._lan_port_watchers: Counter[int] = Counter()
        self.call_list: list[dict[str, Any]] = []
        self.wifi_enabled: bool | None = None

        self._fast_refresh_tasks: dict[int, asyncio.Task[None]] = {}
        # One request at a time towards the box
        self._api_lock = asyncio.Lock()
        self._background_tasks: list[asyncio.Task[None]] = []
        self._wake: dict[str, asyncio.Event] = {}
        self._failing_groups: set[str] = set()
        # When the last pushed event of each LAN host was received
        self._host_event_at: dict[str, float] = {}
        self.events = FreeboxEventListener(
            api,
            self._on_lan_host_event,
            self._on_home_event,
            self._on_events_connection,
        )
        # A home endpoint value change was pushed on the current connection
        self._home_event_seen = False
        # Nodes refreshed after a pushed event, and those with another event
        # received during that refresh (refreshed once more afterwards)
        self._node_event_tasks: dict[int, asyncio.Task[None]] = {}
        self._node_event_pending: set[int] = set()
        # When the alarm node detail was last fetched (monotonic seconds)
        self._alarm_detail_at: float | None = None
        # Box uptime (s) and when it was read (monotonic), for auto reboots
        self._uptime: tuple[float, float] | None = None
        self.io_health = IoHealth()

        self.signals = PubSub()
        # Optional API groups, fetched only while one of their entities is enabled
        self.features = FreeboxFeatures(
            api,
            self._api_lock,
            self.signals,
            self._wake_group,
            lambda coro, name: entry.async_create_background_task(hass, coro, name),
        )
        # False while the box does not answer: every entity is unavailable.
        self.available = True
        # Device registry id of the router (parent of the other devices)
        self.device_id: str | None = None

    # -------------------------------------------------------------------- setup

    async def async_setup(self, syst_datas: Mapping[str, Any]) -> None:
        """Read every data set once, before the entities are created.

        ``syst_datas`` is the system configuration the router was built from
        (see :func:`async_get_system_config`). A failing request is logged:
        the entities of its data set start empty or unknown.
        """
        async with self._api_lock:
            await self._update_device_trackers()
            await self._update_system(syst_datas)
            await self._update_calls()
            await self._update_storage()
            await self._update_home_nodes()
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

    # ------------------------------------------------------ background updates

    def start_background_updates(self) -> None:
        """Start the event listener and one polling loop per data group."""
        groups: dict[str, tuple[Callable[[], Awaitable[None]], Callable[[], Snapshot]]]
        groups = {
            "home": (self._update_home_nodes, self._snapshot_home),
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
                self.config_entry.async_create_background_task(
                    self.hass,
                    self._poll_loop(name, update, snapshot),
                    f"{DOMAIN} poll {name}",
                )
            )
        self._background_tasks.append(
            self.config_entry.async_create_background_task(
                self.hass, self.events.run(), f"{DOMAIN} events"
            )
        )

    @property
    def poll_intervals(self) -> dict[str, float]:
        """Current interval of each polled data group, in seconds.

        The base intervals are options; home nodes and LAN hosts are polled
        more slowly while the box pushes their changes. Groups the box does
        not support are left out.
        """
        options = self.options
        intervals: dict[str, float] = {}
        if self.has_home_automation:
            intervals["home"] = home_interval(
                (node.get("category") for node in self.home_nodes.values()),
                self.home_pushed,
                options.poll_home_interval,
            )
        intervals |= {
            "hosts": hosts_interval(
                self.events.lan_pushed, options.poll_hosts_interval
            ),
            "system": options.poll_system_interval,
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
        """Run ``update`` at the group's interval, or sooner when woken.

        The interval is read again before each wait: it follows what the box
        pushes. Only the topics whose snapshot changed are published.
        """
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

    def _wake_group(self, name: str) -> None:
        """Poll a group now instead of waiting for its interval.

        Before the loops start, the request is kept: the group then polls as
        soon as its loop starts.
        """
        self._wake.setdefault(name, asyncio.Event()).set()

    # ---------------------------------------------------------------- snapshots
    # Keys are topics; values are compared to find what changed.

    def _snapshot_home(self) -> Snapshot:
        snapshot: Snapshot = {
            node_topic(node_id): (
                node_id in self.present_node_ids,
                node.get("label"),  # renamed in the Freebox app
                node_signature(node),
            )
            for node_id, node in self.home_nodes.items()
        }
        snapshot[TOPIC_NODE_LIST] = frozenset(self.home_nodes)
        return snapshot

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

    @property
    def home_pushed(self) -> bool:
        """True while the box pushes home automation events."""
        return self.events.connected and self._home_event_seen

    def _set_available(self, available: bool) -> None:
        """Record whether the box answers; every entity follows it."""
        if available == self.available:
            return
        self.available = available
        self.signals.publish(TOPIC_AVAILABILITY)

    async def _poll_system(self) -> None:
        """System data; also tells whether the box is reachable at all."""
        try:
            syst_datas = await async_get_system_config(self._api)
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
        await self._update_system(syst_datas)
        if not self.available:
            _LOGGER.info("Freebox %s reachable again", self._host)
            self._set_available(True)
            # Everything may have changed while the box was unreachable.
            for name in self._wake:
                if name != "system":
                    self._wake_group(name)

    # ---------------------------------------------------------- pushed events

    def _on_events_connection(self, connected: bool) -> None:
        """The WebSocket connected or dropped: resynchronise what it covers.

        Events may have been missed while it was down, and the polling
        intervals depend on what is pushed.
        """
        if not connected:
            self._home_event_seen = False
        self._wake_group("hosts")
        self._wake_group("home")

    def _on_lan_host_event(self, event: str, host: Any) -> None:
        """A LAN host address became reachable or unreachable."""
        mac = host_mac(host)
        if mac is None or mac == self.mac:
            self._wake_group("hosts")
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
        """A home automation event: refresh the node it names, or the list.

        Home polling is only relaxed once endpoint value changes (sensor
        triggers) are pushed: other home events do not cover them.
        """
        if event == HOME_VALUE_EVENT and not self._home_event_seen:
            _LOGGER.info("The Freebox pushes home value changes: polling relaxed")
            self._home_event_seen = True
        node_id = event_node_id(result)
        if node_id is None or node_id not in self.home_nodes:
            self._wake_group("home")
            return
        running = self._node_event_tasks.get(node_id)
        if running is not None and not running.done():
            # Refresh in progress: it may read the state from before this
            # event, so refresh once more when it ends.
            self._node_event_pending.add(node_id)
            return
        task = self.config_entry.async_create_background_task(
            self.hass,
            self._refresh_node_after_events(node_id),
            f"{DOMAIN} event refresh node {node_id}",
        )
        # Tasks start eagerly: one may already be over, and must not be kept.
        if not task.done():
            self._node_event_tasks[node_id] = task

    async def _refresh_node_after_events(self, node_id: int) -> None:
        """Refresh a node until no event arrived during the last refresh."""
        try:
            while True:
                self._node_event_pending.discard(node_id)
                await self.async_refresh_node(node_id)
                if node_id not in self._node_event_pending:
                    return
        finally:
            if self._node_event_tasks.get(node_id) is asyncio.current_task():
                del self._node_event_tasks[node_id]

    async def _update_device_trackers(self) -> None:
        """Refresh LAN hosts, plus a synthetic entry for the router itself.

        In bridge mode the hosts list is unavailable: only the router entry is
        kept, and the request is not retried until the next reload.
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

        for host in hosts:
            mac = safe_get(host, "l2ident", "id")
            # A host pushed while the list was being fetched is fresher than it.
            if mac and self._host_event_at.get(mac, 0) <= requested:
                self.devices[mac] = host

        self.devices[self.mac] = {
            "primary_name": self.name,
            "l2ident": {"id": self.mac},
            "vendor_name": "Freebox SAS",
            "host_type": "router",
            "active": True,
            "attrs": self._attrs,
        }

    async def _update_system(self, syst_datas: Mapping[str, Any]) -> None:
        """Refresh temperatures, connection rates and router attributes."""
        for sensor in syst_datas.get("sensors") or []:
            if "id" in sensor:
                sensor_id = str(sensor["id"])
                self.sensors_temperature[sensor_id] = sensor.get("value")
                self.temperature_names[sensor_id] = str(sensor.get("name") or sensor_id)
        # Fan speeds; ids and names vary between models (none on some).
        for fan in syst_datas.get("fans") or []:
            if "id" in fan:
                self.fans[str(fan["id"])] = dict(fan)

        if isinstance(uptime_val := syst_datas.get("uptime_val"), int | float):
            self._uptime = (float(uptime_val), time.monotonic())

        connection_datas: Mapping[str, Any] | None = None
        try:
            connection_datas = await self._api.connection.get_status()
        except FREEBOX_ERRORS as err:
            _LOGGER.warning(
                "Error fetching connection data for %s: %s", self._host, error_text(err)
            )
        if connection_datas:
            self.features.media = connection_datas.get("media")
            for key in CONNECTION_SENSORS_KEYS:
                self.sensors_connection[key] = connection_datas.get(key)
            uptime = syst_datas.get("uptime_val")
            self._attrs = {
                # None when unknown: shown as such in the user's language
                "IPv4": connection_datas.get("ipv4"),
                "IPv6": connection_datas.get("ipv6"),
                "connection_type": connection_datas.get("media"),
                # Boot time, to the minute: read a few milliseconds apart at
                # each poll, it must not look like a change.
                "uptime": (
                    (dt_util.utcnow() - timedelta(seconds=uptime)).replace(
                        second=0, microsecond=0
                    )
                    if isinstance(uptime, int | float)
                    else None
                ),
                "firmware_version": self._sw_v,
                "serial": syst_datas.get("serial"),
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

    async def _update_storage(self) -> None:
        """Refresh disks and RAID arrays."""
        try:
            disks = await self._api.storage.get_disks() or []
            self.disks = {disk["id"]: disk for disk in disks}
        except FREEBOX_ERRORS as err:
            _LOGGER.warning(
                "Error fetching disks for %s: %s", self._host, error_text(err)
            )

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
        """Refresh the LAN switch ports, then the traffic of the watched ones.

        A box that refuses the request from the start (API error) is taken as
        not supporting it: it is not asked again until the next reload.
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
            self._wake_group("lan_ports")  # first values now, not at the next poll

        @callback
        def _release() -> None:
            self._lan_port_watchers[port_id] -= 1

        return _release

    async def _update_home_nodes(self) -> None:
        """Refresh home automation nodes, once the 'home' permission is granted."""
        if not self.has_home_automation:
            return
        if not self.home_granted:
            try:
                permissions = await self._api.get_permissions()
            except FREEBOX_ERRORS as err:
                _LOGGER.warning(
                    "Error checking Freebox permissions: %s", error_text(err)
                )
                return
            self.home_granted = bool((permissions or {}).get("home", False))
            self._set_home_permission_issue(not self.home_granted)
            if not self.home_granted:
                return

        try:
            nodes = await self._api.home.get_home_nodes() or []
        except FREEBOX_ERRORS as err:
            _LOGGER.warning(
                "Error fetching home nodes for %s: %s", self._host, error_text(err)
            )
            return

        present: set[int] = set()
        # A sensor of the alarm changed: its state may have changed too.
        alarm_sensor_changed = False
        for node in nodes:
            if "id" not in node:
                continue
            present.add(node["id"])
            # A node being fast-refreshed holds fresher data (from its detail)
            # than the list: do not move it back.
            if node["id"] in self._fast_refresh_tasks:
                continue
            previous = self.home_nodes.get(node["id"])
            if (
                previous is not None
                and node.get("category") == FreeboxHomeCategory.ALARM
            ):
                # Keep the state read from the detail until it is fetched again.
                self.home_nodes[node["id"]] = {**node, **previous}
                continue
            if (
                previous is not None
                and node.get("category") in ALARM_CATEGORIES
                and node_signature(node) != node_signature(previous)
            ):
                alarm_sensor_changed = True
            self.home_nodes[node["id"]] = node
        self.present_node_ids = present

        # The alarm state is read from the node detail (earlier versions found
        # the list unreliable for it). That request is spared on most polls.
        now = time.monotonic()
        if not alarm_sensor_changed and (
            self._alarm_detail_at is not None
            and now - self._alarm_detail_at < ALARM_DETAIL_INTERVAL
        ):
            return
        self._alarm_detail_at = now
        for node_id, node in list(self.home_nodes.items()):
            if node_id in present and node.get("category") == FreeboxHomeCategory.ALARM:
                with suppress(*FREEBOX_ERRORS):
                    await self._fetch_node(node_id)

    def _set_home_permission_issue(self, missing: bool) -> None:
        """Show (or clear) a repair issue while the 'home' permission is missing."""
        issue_id = f"home_permission_{self.config_entry.entry_id}"
        if not missing:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="home_permission",
            translation_placeholders={"host": self._host},
        )

    async def _update_wifi(self) -> None:
        """Refresh the global Wi-Fi state."""
        try:
            config = await self._api.wifi.get_global_config()
        except FREEBOX_ERRORS as err:
            _LOGGER.warning(
                "Error fetching Wi-Fi state for %s: %s", self._host, error_text(err)
            )
            return
        self.wifi_enabled = bool((config or {}).get("enabled"))

    # ------------------------------------------------------ per-node refreshing

    async def _fetch_node(self, node_id: int) -> None:
        """Fetch one node and merge it into :attr:`home_nodes`."""
        detail = await self._api.home.get_home_node(node_id)
        if detail:
            self.home_nodes[node_id] = {**self.home_nodes.get(node_id, {}), **detail}

    async def async_refresh_node(self, node_id: int) -> None:
        """Fetch one node now; its entities are notified if it changed."""
        before = node_signature(self.home_nodes.get(node_id))
        try:
            async with self._api_lock:
                await self._fetch_node(node_id)
        except FREEBOX_ERRORS as err:
            _LOGGER.debug("Error refreshing home node %s: %s", node_id, error_text(err))
            return
        except Exception:  # runs in background tasks: log, never raise
            _LOGGER.exception("Unexpected error refreshing home node %s", node_id)
            return
        if node_signature(self.home_nodes.get(node_id)) != before:
            self.signals.publish(node_topic(node_id))

    def start_fast_refresh(
        self,
        node_id: int,
        stop_when_stable: bool = True,
        is_done: Callable[[], bool] | None = None,
        initial_signature: tuple[Any, ...] | None = None,
        expect_change: bool = False,
    ) -> None:
        """Poll one node every ``temp_refresh_interval`` seconds until done.

        The stop rule is :class:`~.logic.fast_refresh.FastRefreshTracker`;
        ``initial_signature`` is the node state before the command (default:
        the current one). Starting it again for the same node restarts it.
        Requests never overlap. With ``expect_change`` (a move was asked),
        an io-homecontrol device that never reacts counts against the health
        of its radio stack (see :mod:`.logic.health`).
        """
        self.stop_fast_refresh(node_id)
        if initial_signature is None:
            initial_signature = node_signature(self.home_nodes.get(node_id))
        self._fast_refresh_tasks[node_id] = (
            self.config_entry.async_create_background_task(
                self.hass,
                self._fast_refresh_loop(
                    node_id, stop_when_stable, is_done, initial_signature, expect_change
                ),
                f"{DOMAIN} fast refresh node {node_id}",
            )
        )

    @property
    def fast_refresh_node_ids(self) -> list[int]:
        """Nodes currently followed by a fast refresh."""
        return sorted(self._fast_refresh_tasks)

    def stop_fast_refresh(self, node_id: int) -> None:
        """Cancel the fast refresh of one node, if running."""
        task = self._fast_refresh_tasks.pop(node_id, None)
        if task is not None and not task.done():
            task.cancel()

    async def _fast_refresh_loop(
        self,
        node_id: int,
        stop_when_stable: bool,
        is_done: Callable[[], bool] | None,
        initial_signature: tuple[Any, ...],
        expect_change: bool = False,
    ) -> None:
        """Poll one node until the tracker gives a stop reason."""
        tracker = FastRefreshTracker(
            started=time.monotonic(),
            duration=self.options.temp_refresh_duration,
            initial_signature=initial_signature,
            stop_when_stable=stop_when_stable,
            no_change_timeout=FAST_REFRESH_NO_CHANGE_TIMEOUT,
            is_done=is_done,
        )
        try:
            while True:
                await asyncio.sleep(self.options.temp_refresh_interval)
                await self.async_refresh_node(node_id)
                now = time.monotonic()
                signature = node_signature(self.home_nodes.get(node_id))
                _LOGGER.debug(
                    "Fast refresh node %s at +%.0fs: %s",
                    node_id,
                    now - tracker.started,
                    signature,
                )
                if reason := tracker.update(now, signature):
                    _LOGGER.debug("Fast refresh node %s stopped (%s)", node_id, reason)
                    if expect_change and is_io_homecontrol(
                        self.home_nodes.get(node_id)
                    ):
                        await self._record_io_command(node_id, tracker.changed)
                    return
        finally:
            if self._fast_refresh_tasks.get(node_id) is asyncio.current_task():
                del self._fast_refresh_tasks[node_id]

    # ------------------------------------------------------- io-homecontrol

    @property
    def uptime(self) -> float | None:
        """Seconds since the box booted, None when unknown."""
        if self._uptime is None:
            return None
        uptime, read_at = self._uptime
        return uptime + time.monotonic() - read_at

    async def _record_io_command(self, node_id: int, reacted: bool) -> None:
        """Record the outcome of a move; act when the radio stack looks hung."""
        now = time.monotonic()
        self.io_health.record(now, reacted)
        issue_id = f"io_homecontrol_{self.config_entry.entry_id}"
        if reacted:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return
        _LOGGER.warning(
            "io-homecontrol device %s did not react to a command",
            node_label(self.home_nodes.get(node_id) or {"id": node_id}),
        )
        if not self.io_health.hung(now):
            return
        reboot = self.options.auto_reboot and may_auto_reboot(self.uptime)
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=(
                "io_homecontrol_rebooted" if reboot else "io_homecontrol_unresponsive"
            ),
            translation_placeholders={"host": self._host},
        )
        if not reboot:
            _LOGGER.warning(
                "io-homecontrol of Freebox %s looks hung: reboot the box", self._host
            )
            return
        _LOGGER.warning(
            "io-homecontrol of Freebox %s looks hung: rebooting the box", self._host
        )
        self.io_health.reset()
        try:
            await self.reboot()
        except FREEBOX_ERRORS as err:
            _LOGGER.error(
                "Automatic reboot of Freebox %s failed: %s", self._host, error_text(err)
            )

    # ----------------------------------------------------------------- actions

    async def async_set_endpoint(
        self, node_id: int, endpoint_id: int, value: Any
    ) -> None:
        """Send a value to a home node endpoint (a command)."""
        async with self._api_lock:
            await self._api.home.set_home_endpoint_value(
                node_id, endpoint_id, {"value": value}
            )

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
        self._wake_group("calls")

    async def set_wifi_enabled(self, enabled: bool) -> None:
        """Switch the Wi-Fi on or off."""
        async with self._api_lock:
            await self._api.wifi.set_global_config({"enabled": enabled})
        self.wifi_enabled = enabled
        self.signals.publish(TOPIC_WIFI)
        # Confirm with the box's own state
        self._wake_group("wifi")

    async def close(self) -> None:
        """Stop background work, wait for it to end, then close the API session.

        Waiting matters: a task blocked on the request lock would otherwise
        resume on a closed session.
        """
        tasks = [
            *self._background_tasks,
            *self._fast_refresh_tasks.values(),
            *self._node_event_tasks.values(),
            *self.features.tasks,
        ]
        self._background_tasks.clear()
        self._fast_refresh_tasks.clear()
        self._node_event_tasks.clear()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await async_close_api(self._api)

    # -------------------------------------------------------------- properties

    def reports_device(self, device: dr.DeviceEntry) -> bool:
        """True when ``device`` is the router or something the box still reports.

        Used to tell stale devices (deletable by the user) from live ones.
        """
        identifiers = {
            ident for domain, ident in device.identifiers if domain == DOMAIN
        }
        live = {
            self.mac,
            *(node_device_identifier(self.mac, i) for i in self.present_node_ids),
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
            "sw_version": self._sw_v,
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
