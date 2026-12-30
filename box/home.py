"""Freebox Home: home automation nodes, alarm, commands and io-homecontrol health.

Owned by the router (:attr:`FreeboxRouter.home`), which polls it as the
``home`` group and forwards pushed home events. Requests share the router's
lock: never a burst on the box.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine, Iterable, Mapping
import logging
import time
from typing import Any, Protocol

from custom_components.freebox_home.api import FreeboxClient, HttpRequestError
from custom_components.freebox_home.const import (
    DOMAIN,
    FAST_REFRESH_NO_CHANGE_TIMEOUT,
    FreeboxHomeCategory,
)
from custom_components.freebox_home.logic.fast_refresh import FastRefreshTracker
from custom_components.freebox_home.logic.health import IoHealth, may_auto_reboot
from custom_components.freebox_home.logic.nodes import (
    Reaction,
    alarm_state,
    cover_position,
    endpoint_value,
    find_endpoint_id,
    is_io_homecontrol,
    node_label,
    node_signature,
    position_endpoint_id,
    signal_values,
    with_signal_value,
)
from custom_components.freebox_home.logic.polling import (
    ALARM_CATEGORIES,
    ALARM_DETAIL_INTERVAL,
    COVER_READ_INTERVAL,
    HOME_FAILURES_UNAVAILABLE,
    HOME_VALUE_EVENT,
    PERMISSIONS_RECHECK_INTERVAL,
    event_node_id,
    home_interval,
)
from custom_components.freebox_home.logic.pubsub import (
    TOPIC_NODE_LIST,
    PubSub,
    node_topic,
)
from custom_components.freebox_home.logic.utilities import error_text
from custom_components.freebox_home.logic.validation import FreeboxOptions

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .connect import CONNECTION_ERRORS, FREEBOX_ERRORS

_LOGGER = logging.getLogger(__name__)


class HomeRouter(Protocol):
    """What :class:`FreeboxHome` needs from the router that owns it."""

    options: FreeboxOptions

    @property
    def uptime(self) -> float | None:
        """Seconds since the box booted, None when unknown."""

    def wake_group(self, name: str) -> None:
        """Poll a group now."""

    def check_reachable(self, err: Exception) -> None:
        """Check whether the box is down after a request without answer."""

    def create_task(
        self, coro: Coroutine[Any, Any, None], name: str
    ) -> asyncio.Task[None]:
        """Start a background task of the config entry."""

    async def reboot(self) -> None:
        """Reboot the box."""


class FreeboxHome:
    """Home automation state of one Freebox, and the requests that keep it."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        host: str,
        api: FreeboxClient,
        api_lock: asyncio.Lock,
        signals: PubSub,
        router: HomeRouter,
    ) -> None:
        """Share the router's session, lock and signals."""
        self._hass = hass
        self._entry_id = entry_id
        self._host = host
        self._api = api
        self._api_lock = api_lock
        self._signals = signals
        self._router = router

        self.granted = False
        self.nodes: dict[int, dict[str, Any]] = {}
        # Ids in the last node list: a vanished node keeps its data (entities
        # must not crash) but goes unavailable.
        self.present_node_ids: set[int] = set()
        self.io_health = IoHealth()
        # Failed readings of the node list in a row
        self._failures = 0
        # Cover positions in the last node list (node details may be fresher)
        self._listed_positions: dict[int, int | None] = {}

        self._fast_refresh_tasks: dict[int, asyncio.Task[None]] = {}
        # Nodes refreshing after an event, and those to refresh once more
        self._node_event_tasks: dict[int, asyncio.Task[None]] = {}
        self._node_event_pending: set[int] = set()
        # A home endpoint value change was pushed on the current connection
        self._event_seen = False
        # Monotonic time of the last alarm node detail fetch
        self._alarm_detail_at: float | None = None
        # Failed readings in a row of the detail of an alarm node
        self._detail_failures: dict[int, int] = {}
        # Covers read directly: time of the last read (of any, of each), last raw
        # value, and those seen moving, read at each poll until they are still
        self._cover_read_at: float | None = None
        self._covers_read_at: dict[int, float] = {}
        self._covers_read: dict[int, Any] = {}
        self._covers_moving: set[int] = set()
        # Oddities already logged (refused reads, unknown alarm states)
        self._logged: set[tuple[Any, ...]] = set()
        # Monotonic time of the last permission check, while 'home' is missing
        self._permissions_checked_at: float | None = None

    # ------------------------------------------------------------------ polling

    def interval(self, events_connected: bool, configured: int) -> float:
        """Poll interval (s): the configured one, relaxed while changes are pushed."""
        return home_interval(
            (node.get("category") for node in self.nodes.values()),
            self.pushed(events_connected),
            configured,
        )

    def pushed(self, events_connected: bool) -> bool:
        """True while the box pushes home automation events."""
        return events_connected and self._event_seen

    @property
    def available(self) -> bool:
        """False once the box repeatedly failed to give its home nodes."""
        return self._failures < HOME_FAILURES_UNAVAILABLE

    def node_available(self, node_id: int) -> bool:
        """True while the node is listed and its state can be read."""
        return (
            self.available
            and node_id in self.present_node_ids
            and self._detail_failures.get(node_id, 0) < HOME_FAILURES_UNAVAILABLE
        )

    def snapshot(self) -> dict[str, Any]:
        """Topic -> value, compared before and after a poll."""
        snapshot: dict[str, Any] = {
            node_topic(node_id): (
                self.node_available(node_id),
                node.get("label"),  # renamed in the Freebox app
                node_signature(node),
            )
            for node_id, node in self.nodes.items()
        }
        snapshot[TOPIC_NODE_LIST] = frozenset(self.nodes)
        return snapshot

    async def async_update(self) -> None:
        """Refresh the nodes, once the 'home' permission is granted."""
        if not await self._permission_granted():
            return
        try:
            nodes = await self._api.home.get_home_nodes() or []
        except FREEBOX_ERRORS as err:
            # Once per outage: the nodes are read every few seconds.
            _LOGGER.log(
                logging.DEBUG if self._failures else logging.WARNING,
                "Error fetching home nodes for %s: %s",
                self._host,
                error_text(err),
            )
            self._failures += 1
            self._router.check_reachable(err)
            return
        if self._failures:
            _LOGGER.info("Home nodes of %s available again", self._host)
            self._failures = 0
        alarm_sensor_changed = self._merge_nodes(nodes)
        await self._refresh_alarm_detail(force=alarm_sensor_changed)
        await self._read_a_cover()

    async def _permission_granted(self) -> bool:
        """Check the 'home' permission until granted (once a minute at most)."""
        if self.granted:
            return True
        # Not at every poll (every few seconds): once a minute is enough.
        checked = self._permissions_checked_at
        now = time.monotonic()
        if checked is not None and now - checked < PERMISSIONS_RECHECK_INTERVAL:
            return False
        self._permissions_checked_at = now
        try:
            # Checked before: ask the box again, not the session's login answer
            permissions = await self._api.get_permissions(refresh=checked is not None)
        except FREEBOX_ERRORS as err:
            _LOGGER.warning("Error checking Freebox permissions: %s", error_text(err))
            self._router.check_reachable(err)
            return False
        self.granted = bool((permissions or {}).get("home", False))
        self._set_permission_issue(missing=not self.granted)
        return self.granted

    def _merge_nodes(self, nodes: Iterable[dict[str, Any]]) -> bool:
        """Merge the node list; True when a sensor of the alarm changed."""
        present: set[int] = set()
        alarm_sensor_changed = False
        for node in nodes:
            if "id" not in node:
                continue
            node_id = node["id"]
            present.add(node_id)
            position = cover_position(node)
            listed_move = self._listed_positions.get(node_id, position) != position
            self._listed_positions[node_id] = position
            # A node being fast-refreshed holds fresher data (from its detail)
            # than the list: do not move it back.
            if node_id in self._fast_refresh_tasks:
                continue
            previous = self.nodes.get(node_id)
            category = node.get("category")
            if previous is not None and category == FreeboxHomeCategory.ALARM:
                # Keep the state read from the detail until it is fetched again.
                self.nodes[node_id] = {**node, **previous}
                continue
            if (
                previous is not None
                and category in ALARM_CATEGORIES
                and node_signature(node) != node_signature(previous)
            ):
                alarm_sensor_changed = True
            if previous is not None and not listed_move:
                node = self._keep_position(node, previous)
            self.nodes[node_id] = node
            if listed_move:
                self._follow_outside_move(node_id, node, previous)
        self.present_node_ids = present
        return alarm_sensor_changed

    @staticmethod
    def _keep_position(
        node: dict[str, Any], previous: dict[str, Any]
    ) -> dict[str, Any]:
        """Keep the known position while the list repeats its own.

        It was read since, from the node detail or directly: the list is late.
        """
        if cover_position(previous) in (None, cover_position(node)):
            return node
        endpoint_id = position_endpoint_id(node)
        if endpoint_id is None:
            return node
        return with_signal_value(
            node, endpoint_id, endpoint_value(previous, endpoint_id)
        )

    async def _read_a_cover(self) -> None:
        """Read the position of one cover directly, in turn.

        The node list may miss the moves made with a remote. One seen moving goes
        first, at each poll, until its position no longer changes.
        """
        covers = [
            node_id
            for node_id in self.present_node_ids
            if node_id not in self._fast_refresh_tasks
            and position_endpoint_id(self.nodes.get(node_id)) is not None
        ]
        moving = [node_id for node_id in covers if node_id in self._covers_moving]
        now, last = time.monotonic(), self._cover_read_at
        if not covers or (
            not moving and last is not None and now - last < COVER_READ_INTERVAL
        ):
            return
        node_id = min(moving or covers, key=lambda i: self._covers_read_at.get(i, 0))
        self._cover_read_at = self._covers_read_at[node_id] = now
        try:
            await self._read_cover(node_id)
        except FREEBOX_ERRORS as err:
            _LOGGER.debug("Error reading cover %s: %s", node_id, error_text(err))

    async def _read_cover(self, node_id: int) -> None:
        """Read one position directly, or the node detail if the box refuses."""
        node = self.nodes[node_id]
        endpoint_id = position_endpoint_id(node)
        assert endpoint_id is not None
        value = await self._read_endpoint(node_id, endpoint_id)
        if value is None:
            self._covers_moving.discard(node_id)
            await self._fetch_node(node_id)
            return
        if value == self._covers_read.get(node_id):
            self._covers_moving.discard(node_id)
        self._covers_read[node_id] = value
        known = cover_position(node)
        read = with_signal_value(node, endpoint_id, value)
        if cover_position(read) == known:
            return
        _LOGGER.info(
            "Cover %s: %s %% read directly, %s %% known from the node",
            node_label(node),
            cover_position(read),
            known,
        )
        self._covers_moving.add(node_id)
        self.nodes[node_id] = read

    async def _read_endpoint(self, node_id: int, endpoint_id: int) -> Any:
        """Value of one endpoint, read directly; None when the box refuses."""
        try:
            answer = await self._api.home.get_home_endpoint_value(node_id, endpoint_id)
        except HttpRequestError as err:
            self._log_once(
                "The Freebox refuses to read endpoint %s of home node %s: %s",
                endpoint_id,
                node_id,
                error_text(err),
            )
            return None
        return answer.get("value") if isinstance(answer, Mapping) else None

    def _log_once(self, message: str, *args: Any) -> None:
        """Warn, only the first time."""
        if (message, *args) not in self._logged:
            self._logged.add((message, *args))
            _LOGGER.warning(message, *args)

    def _follow_outside_move(
        self, node_id: int, node: dict[str, Any], previous: dict[str, Any] | None
    ) -> None:
        """Follow a cover moved by a remote or the Freebox app, if still between ends.

        From the list, the caller checked that the position changed *in the list*:
        a list late on the node detail must not start one fast refresh after another.
        """
        position, known = cover_position(node), cover_position(previous)
        if position is None or known in (None, position) or not 0 < position < 100:
            return
        self._covers_moving.add(node_id)  # its detail may stop short of the end
        self.start_fast_refresh(node_id, initial_signature=node_signature(previous))

    async def _refresh_alarm_detail(self, force: bool) -> None:
        """Read the alarm state from its node detail; spared on most polls.

        Earlier versions found the list unreliable for the alarm state.
        """
        now = time.monotonic()
        last = self._alarm_detail_at
        if not force and last is not None and now - last < ALARM_DETAIL_INTERVAL:
            return
        self._alarm_detail_at = now
        for node_id, node in list(self.nodes.items()):
            if (
                node_id in self.present_node_ids
                and node.get("category") == FreeboxHomeCategory.ALARM
            ):
                try:
                    await self._fetch_node(node_id)
                except FREEBOX_ERRORS as err:
                    failures = self._detail_failures.get(node_id, 0) + 1
                    self._detail_failures[node_id] = failures
                    _LOGGER.log(
                        logging.WARNING if failures == 1 else logging.DEBUG,
                        "Error reading the alarm %s: %s",
                        node_label(node),
                        error_text(err),
                    )

    def _set_permission_issue(self, missing: bool) -> None:
        """Show (or clear) a repair issue while the 'home' permission is missing."""
        issue_id = f"home_permission_{self._entry_id}"
        if not missing:
            ir.async_delete_issue(self._hass, DOMAIN, issue_id)
            return
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="home_permission",
            translation_placeholders={"host": self._host},
        )

    # ------------------------------------------------------------ pushed events

    def on_events_connection(self, connected: bool) -> None:
        """WebSocket up or down: value changes are no longer known to be pushed."""
        if not connected:
            self._event_seen = False

    def on_event(self, event: str, result: Any) -> None:
        """Refresh the node a home event names, or the whole list.

        Home polling relaxes only once endpoint value changes (sensor triggers)
        are pushed: other home events do not cover them.
        """
        if event == HOME_VALUE_EVENT and not self._event_seen:
            _LOGGER.info("The Freebox pushes home value changes: polling relaxed")
            self._event_seen = True
        node_id = event_node_id(result)
        if node_id is None or node_id not in self.nodes:
            self._router.wake_group("home")
            return
        running = self._node_event_tasks.get(node_id)
        if running is not None and not running.done():
            # Refresh in progress: it may read the state from before this
            # event, so refresh once more when it ends.
            self._node_event_pending.add(node_id)
            return
        task = self._router.create_task(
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
                await self.async_refresh_node(node_id, follow=True)
                if node_id not in self._node_event_pending:
                    return
        finally:
            if self._node_event_tasks.get(node_id) is asyncio.current_task():
                del self._node_event_tasks[node_id]

    # ------------------------------------------------------ per-node refreshing

    async def _fetch_node(self, node_id: int) -> None:
        """Fetch one node and merge it into :attr:`nodes`."""
        detail = await self._api.home.get_home_node(node_id)
        if detail:
            node = {**self.nodes.get(node_id, {}), **detail}
            if node.get("category") == FreeboxHomeCategory.ALARM:
                node = await self._with_alarm_state(node_id, node)
            self.nodes[node_id] = node
        if self._detail_failures.pop(node_id, 0):
            _LOGGER.info("Alarm of %s readable again", self._host)

    async def _with_alarm_state(
        self, node_id: int, node: dict[str, Any]
    ) -> dict[str, Any]:
        """Add the alarm state, read directly when the node does not hold it."""
        endpoint_id = find_endpoint_id(
            (node.get("type") or {}).get("endpoints"), "signal", "state"
        )
        if endpoint_id is None:
            self._log_once("The alarm %s has no state endpoint", node_label(node))
            return node
        if not (value := endpoint_value(node, endpoint_id)):
            value = await self._read_endpoint(node_id, endpoint_id)
            node = with_signal_value(node, endpoint_id, value)
        if alarm_state(value) is None:
            self._log_once("Unknown state of the alarm %s: %r", node_label(node), value)
        return node

    async def async_refresh_node(self, node_id: int, follow: bool = False) -> bool:
        """Fetch one node now, notify its entities if it changed; False on error.

        ``follow``: a cover found moving is then followed until it stops.
        """
        before = node_signature(self.nodes.get(node_id))
        try:
            async with self._api_lock:
                previous = self.nodes.get(node_id)
                await self._fetch_node(node_id)
        except FREEBOX_ERRORS as err:
            _LOGGER.debug("Error refreshing home node %s: %s", node_id, error_text(err))
            return False
        except Exception:  # runs in background tasks: log, never raise
            _LOGGER.exception("Unexpected error refreshing home node %s", node_id)
            return False
        if follow and node_id not in self._fast_refresh_tasks:
            # Before publishing: the cover shows its travel while it is followed
            self._follow_outside_move(node_id, self.nodes[node_id], previous)
        if node_signature(self.nodes.get(node_id)) != before:
            self._signals.publish(node_topic(node_id))
        return True

    def start_fast_refresh(
        self,
        node_id: int,
        stop_when_stable: bool = True,
        is_done: Callable[[], bool] | None = None,
        initial_signature: tuple[Any, ...] | None = None,
        reaction: Callable[[], Reaction | None] | None = None,
    ) -> None:
        """Poll one node every ``temp_refresh_interval`` s until done (restarts).

        ``initial_signature``: node state before the command (default: current).
        ``reaction``, asked at the end: how the device answered (None: unknown);
        it tells about the box's io-homecontrol (:meth:`_record_reaction`).
        """
        self.stop_fast_refresh(node_id)
        if initial_signature is None:
            initial_signature = node_signature(self.nodes.get(node_id))
        self._fast_refresh_tasks[node_id] = self._router.create_task(
            self._fast_refresh_loop(
                node_id, stop_when_stable, is_done, initial_signature, reaction
            ),
            f"{DOMAIN} fast refresh node {node_id}",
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
        reaction: Callable[[], Reaction | None] | None = None,
    ) -> None:
        """Poll one node until the tracker gives a stop reason."""
        tracker = FastRefreshTracker(
            started=time.monotonic(),
            duration=self._router.options.temp_refresh_duration,
            initial_signature=initial_signature,
            stop_when_stable=stop_when_stable,
            no_change_timeout=FAST_REFRESH_NO_CHANGE_TIMEOUT,
            is_done=is_done,
        )
        try:
            while True:
                await asyncio.sleep(self._router.options.temp_refresh_interval)
                answered = await self.async_refresh_node(node_id)
                now = time.monotonic()
                signature = node_signature(self.nodes.get(node_id))
                _LOGGER.debug(
                    "Fast refresh node %s at +%.0fs: %s",
                    node_id,
                    now - tracker.started,
                    signal_values(self.nodes.get(node_id)),
                )
                if reason := tracker.update(now, signature):
                    _LOGGER.debug("Fast refresh node %s stopped (%s)", node_id, reason)
                    # A box that no longer answers tells nothing about its radio.
                    verdict = reaction() if reaction is not None and answered else None
                    break
        finally:
            if self._fast_refresh_tasks.get(node_id) is asyncio.current_task():
                del self._fast_refresh_tasks[node_id]
        # No longer followed: covers end their travel.
        self._signals.publish(node_topic(node_id))
        if verdict is not None and is_io_homecontrol(self.nodes.get(node_id)):
            await self._record_reaction(node_id, verdict)

    # ----------------------------------------------------------- io-homecontrol

    async def _record_reaction(self, node_id: int, reaction: Reaction) -> None:
        """Judge the box's io-homecontrol from the answer to a move.

        False positions only raise an issue: the motor may well have obeyed, so
        they neither count as failures nor reboot the box.
        """
        issue_id = f"io_false_position_{self._entry_id}"
        if reaction is not Reaction.FALSE_POSITION:
            if reaction is Reaction.MOVED:
                ir.async_delete_issue(self._hass, DOMAIN, issue_id)
            await self._record_io_command(node_id, reaction is Reaction.MOVED)
            return
        node = self.nodes[node_id]
        device, position = node_label(node), cover_position(node)
        _LOGGER.warning(
            "Freebox %s reports a false position for %s: %s %%",
            self._host,
            device,
            position,
        )
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="io_homecontrol_false_position",
            translation_placeholders={
                "host": self._host,
                "device": str(device),
                "position": str(position),
            },
        )

    async def _record_io_command(self, node_id: int, reacted: bool) -> None:
        """Record the outcome of a move; act when the radio stack looks hung."""
        now = time.monotonic()
        self.io_health.record(now, node_id, reacted)
        issue_id = f"io_homecontrol_{self._entry_id}"
        if reacted:
            ir.async_delete_issue(self._hass, DOMAIN, issue_id)
            return
        _LOGGER.warning(
            "io-homecontrol device %s did not react to a command",
            node_label(self.nodes.get(node_id) or {"id": node_id}),
        )
        if not self.io_health.hung(now):
            return
        options = self._router.options
        reboot = options.auto_reboot and may_auto_reboot(self._router.uptime)
        if reboot:
            reboot = await self._auto_reboot()
        else:
            _LOGGER.warning(
                "io-homecontrol of Freebox %s looks hung: reboot the box", self._host
            )
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=(
                "io_homecontrol_rebooted" if reboot else "io_homecontrol_unresponsive"
            ),
            translation_placeholders={"host": self._host},
        )

    async def _auto_reboot(self) -> bool:
        """Reboot the box; False when it refuses (missing permission...)."""
        _LOGGER.warning(
            "io-homecontrol of Freebox %s looks hung: rebooting the box", self._host
        )
        self.io_health.reset()
        try:
            await self._router.reboot()
        except FREEBOX_ERRORS as err:
            _LOGGER.error(
                "Automatic reboot of Freebox %s failed: %s", self._host, error_text(err)
            )
            # Without any answer, the box may well be rebooting
            return isinstance(err, CONNECTION_ERRORS)
        return True

    # ------------------------------------------------------------------ actions

    async def async_set_endpoint(
        self, node_id: int, endpoint_id: int, value: Any
    ) -> None:
        """Send a value to a home node endpoint (a command)."""
        async with self._api_lock:
            await self._api.home.set_home_endpoint_value(
                node_id, endpoint_id, {"value": value}
            )

    # ---------------------------------------------------------------- lifecycle

    def take_tasks(self) -> list[asyncio.Task[None]]:
        """Running fast refresh and event refresh tasks, forgotten (for closing)."""
        tasks = [*self._fast_refresh_tasks.values(), *self._node_event_tasks.values()]
        self._fast_refresh_tasks.clear()
        self._node_event_tasks.clear()
        return tasks
