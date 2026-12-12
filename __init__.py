"""Freebox Home integration for Home Assistant.

Follows a Freebox (router, connected hosts, storage, Freebox Home devices)
through its WebSocket events and per-group polling, and optionally reboots it
on a schedule.
"""

from __future__ import annotations

from datetime import date, datetime
import logging

from freebox_api.exceptions import AuthorizationError, InvalidTokenError

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
)
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .const import CONF_REGISTRATION_NAME, DOMAIN, PLATFORMS, SERVICE_REBOOT
from .migration import is_disk_unique_id, new_device_identifier, new_unique_id
from .open_helper import AppTokenMissingError, async_open_freebox
from .router import (
    FREEBOX_ERRORS,
    FreeboxAuthError,
    FreeboxConfigEntry,
    FreeboxRouter,
    FreeboxUnreachableError,
    async_close_api,
    async_get_system_config,
    async_remove_token,
    async_secure_token,
    get_api,
)
from .utilities import is_reboot_due, is_token_refused
from .validation import FreeboxOptions, sanitize_options

_LOGGER = logging.getLogger(__name__)

# Configured from the UI only: a ``freebox_home:`` YAML block is reported.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

REBOOT_STORE_VERSION = 1
# Home Assistant version from which the deprecated reboot action is removed
REBOOT_SERVICE_REMOVAL = "2027.6.0"
# Entries below this minor version still have the unique IDs of version 1
STABLE_UNIQUE_IDS_MINOR_VERSION = 2
# ... and below this one, home node and disk devices identified by their bare
# id (3 was a development step: same rewrite)
SCOPED_DEVICE_IDS_MINOR_VERSION = 4


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the domain actions."""

    async def async_reboot(call: ServiceCall) -> None:
        """Deprecated action: reboot every configured Freebox.

        Each use raises a repair issue pointing to the reboot button.
        """
        ir.async_create_issue(
            hass,
            DOMAIN,
            "deprecated_reboot_service",
            breaks_in_ha_version=REBOOT_SERVICE_REMOVAL,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="deprecated_reboot_service",
        )
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.state is not ConfigEntryState.LOADED:
                continue
            try:
                await entry.runtime_data.reboot()
            except FREEBOX_ERRORS as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="action_failed",
                    translation_placeholders={"error": str(err)},
                ) from err

    hass.services.async_register(DOMAIN, SERVICE_REBOOT, async_reboot)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FreeboxConfigEntry) -> bool:
    """Connect to the Freebox, run the first poll and set up the platforms."""
    host = entry.data[CONF_HOST]
    port = entry.data[CONF_PORT]
    options = sanitize_options(entry.options)

    api = await get_api(hass, host, entry.data.get(CONF_REGISTRATION_NAME))
    try:
        # Never ask for a new token here: it would show a request on the box
        # front panel nobody is waiting for. Reauthentication does it.
        await async_open_freebox(hass, api, host, port, request_token=False)
        await async_secure_token(hass, api)
        freebox_config = await async_get_system_config(api)
        router = FreeboxRouter(hass, entry, api, freebox_config, options)
        await router.async_setup(freebox_config)
    except BaseException as err:
        # Never leak the HTTP session, whatever happened
        await async_close_api(api)
        # Only a missing or refused token needs the user: a login refused
        # for another reason (rate limit...) is retried.
        if isinstance(err, (AppTokenMissingError, FreeboxAuthError)) or (
            isinstance(err, AuthorizationError) and is_token_refused(err)
        ):
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="auth_failed",
                translation_placeholders={"host": host, "error": str(err)},
            ) from err
        if isinstance(
            err, (InvalidTokenError, FreeboxUnreachableError, *FREEBOX_ERRORS)
        ):
            raise ConfigEntryNotReady(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={
                    "host": host,
                    "port": str(port),
                    "error": str(err),
                },
            ) from err
        raise

    _LOGGER.info(
        "Connected to %s (%s) at %s:%s", router.name, router.model_id, host, port
    )
    entry.runtime_data = router
    router.async_register_device()
    if entry.minor_version < STABLE_UNIQUE_IDS_MINOR_VERSION:
        _async_migrate_unique_ids(hass, entry, router)
    if entry.minor_version < SCOPED_DEVICE_IDS_MINOR_VERSION:
        _async_migrate_device_identifiers(hass, entry, router)

    await _async_setup_scheduled_reboot(hass, entry, router, options)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    router.start_background_updates()

    async def _async_close(_event: Event) -> None:
        """Log out from the box when Home Assistant stops."""
        await router.close()

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_close)
    )
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


@callback
def _async_migrate_unique_ids(
    hass: HomeAssistant, entry: FreeboxConfigEntry, router: FreeboxRouter
) -> None:
    """Rewrite the unique IDs of version 1 to stable keys (see :mod:`.migration`).

    Runs once, before the platforms create their entities: the registry
    keeps each entity_id, its history and customisations. It needs the
    temperature sensors reported by the box, hence here rather than in
    ``async_migrate_entry``.
    """
    registry = er.async_get(hass)
    temperature_ids = {
        name: sensor_id for sensor_id, name in router.temperature_names.items()
    }
    migrated = 0
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        new_id = new_unique_id(
            entity.domain, entity.unique_id, router.mac, temperature_ids
        )
        if new_id is None:
            continue
        try:
            registry.async_update_entity(entity.entity_id, new_unique_id=new_id)
        except ValueError as err:  # an entity already has the new unique id
            _LOGGER.warning("Could not migrate %s: %s", entity.entity_id, err)
            continue
        migrated += 1
    _LOGGER.info("Migrated the unique IDs of %d entities to stable keys", migrated)
    hass.config_entries.async_update_entry(
        entry, minor_version=STABLE_UNIQUE_IDS_MINOR_VERSION
    )


@callback
def _async_migrate_device_identifiers(
    hass: HomeAssistant, entry: FreeboxConfigEntry, router: FreeboxRouter
) -> None:
    """Scope home node and disk devices to the box (see :mod:`.migration`).

    Runs before the platforms create their entities, after the unique ID
    rewrite: a device is a disk when all its entities are disk partition
    sensors. A device that held both a node and a disk keeps the node; the
    disk sensors then get a device of their own.
    """
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    migrated = 0
    for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
        device_entities = er.async_entries_for_device(
            entities, device.id, include_disabled_entities=True
        )
        is_disk = bool(device_entities) and all(
            is_disk_unique_id(entity.unique_id, router.mac)
            for entity in device_entities
        )
        identifiers = set()
        for domain, ident in device.identifiers:
            new_ident = (
                new_device_identifier(ident, router.mac, is_disk)
                if domain == DOMAIN
                else None
            )
            identifiers.add((domain, ident if new_ident is None else new_ident))
        if identifiers == device.identifiers:
            continue
        try:
            devices.async_update_device(device.id, new_identifiers=identifiers)
        except dr.DeviceIdentifierCollisionError as err:
            _LOGGER.warning("Could not migrate device %s: %s", device.name, err)
            continue
        migrated += 1
    _LOGGER.info("Migrated the identifiers of %d devices", migrated)
    hass.config_entries.async_update_entry(
        entry, minor_version=SCOPED_DEVICE_IDS_MINOR_VERSION
    )


async def _async_setup_scheduled_reboot(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    router: FreeboxRouter,
    options: FreeboxOptions,
) -> None:
    """Reboot the box every ``reboot_interval_days`` days at ``reboot_time`` (local).

    The date of the last reboot is persisted, so restarting Home Assistant
    neither postpones nor skips a reboot. When the schedule is first enabled,
    today becomes day 0 and the first reboot happens N days later.
    """
    store: Store[dict[str, str]] = Store(
        hass, REBOOT_STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.reboot"
    )
    if options.reboot_interval_days <= 0:
        # Forget the last reboot: enabling the schedule again starts at day 0
        # instead of rebooting the same night.
        await store.async_remove()
        return

    stored = await store.async_load() or {}
    try:
        last_reboot: date | None = date.fromisoformat(stored["last_reboot"])
    except (KeyError, ValueError):
        last_reboot = None
    if last_reboot is None:
        last_reboot = dt_util.now().date()
        await store.async_save({"last_reboot": last_reboot.isoformat()})

    hour, minute = options.reboot_hour_minute

    async def _async_reboot_if_due(now: datetime) -> None:
        """Run daily at the reboot time; reboot when the interval has elapsed."""
        nonlocal last_reboot
        today = dt_util.as_local(now).date()
        if not is_reboot_due(last_reboot, today, options.reboot_interval_days):
            return
        _LOGGER.info(
            "Scheduled reboot (every %d day(s) at %02d:%02d)",
            options.reboot_interval_days,
            hour,
            minute,
        )
        # Saved before rebooting: a failed reboot is not retried every day.
        last_reboot = today
        await store.async_save({"last_reboot": today.isoformat()})
        try:
            await router.reboot()
        except FREEBOX_ERRORS as err:
            _LOGGER.error("Scheduled reboot failed: %s", err)

    entry.async_on_unload(
        async_track_time_change(
            hass, _async_reboot_if_due, hour=hour, minute=minute, second=0
        )
    )
    _LOGGER.debug(
        "Scheduled reboot every %d day(s) at %02d:%02d local time, last on %s",
        options.reboot_interval_days,
        hour,
        minute,
        last_reboot,
    )


async def _async_reload_entry(hass: HomeAssistant, entry: FreeboxConfigEntry) -> None:
    """Reload the entry when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: FreeboxConfigEntry) -> bool:
    """Unload the platforms and close the connection."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.close()
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: FreeboxConfigEntry) -> None:
    """Forget the reboot schedule and the application token of a deleted entry.

    Without the token, adding the box again shows a new request on its front
    panel instead of reusing a token that may have been revoked.
    """
    await Store(
        hass, REBOOT_STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.reboot"
    ).async_remove()
    await async_remove_token(hass, entry.data[CONF_HOST])


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: FreeboxConfigEntry, device: DeviceEntry
) -> bool:
    """Allow deleting a device the box no longer reports (stale device).

    The router itself and the devices the box still reports are kept: they
    would come back at the next update.
    """
    return not entry.runtime_data.reports_device(device)
