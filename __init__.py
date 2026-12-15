"""Freebox Home integration for Home Assistant.

Follows a Freebox (router, connected hosts, storage, Freebox Home devices)
through its WebSocket events and per-group polling, and reboots it when its
io-homecontrol stack hangs or, optionally, on a schedule.
"""

from __future__ import annotations

from datetime import date, datetime
import logging

from freebox_api.exceptions import AuthorizationError, InvalidTokenError
import probatio

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, ServiceCall
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .box.api import (
    FREEBOX_ERRORS,
    FreeboxAuthError,
    FreeboxUnreachableError,
    async_close_api,
    async_get_system_config,
    async_remove_token,
    async_secure_token,
    get_api,
)
from .box.open_helper import AppTokenMissingError, async_open_freebox
from .box.router import FreeboxConfigEntry, FreeboxRouter, events_store
from .const import (
    CONF_REGISTRATION_NAME,
    CONFIG_ENTRY_MINOR_VERSION,
    CONFIG_ENTRY_VERSION,
    DOMAIN,
    PLATFORMS,
    SERVICE_ADD_DOWNLOAD,
    SERVICE_REBOOT,
)
from .logic.utilities import is_reboot_due, is_token_refused
from .logic.validation import FreeboxOptions, sanitize_options

_LOGGER = logging.getLogger(__name__)

# Configured from the UI only: a ``freebox_home:`` YAML block is reported.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

REBOOT_STORE_VERSION = 1
# Home Assistant version from which the deprecated reboot action is removed
REBOOT_SERVICE_REMOVAL = "2027.6.0"

ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_URL = "url"
ADD_DOWNLOAD_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Required(ATTR_URL): cv.string,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the domain actions."""

    async def async_reboot(call: ServiceCall) -> None:
        """Deprecated: reboot every loaded Freebox; raises a repair issue."""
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

    async def async_add_download(call: ServiceCall) -> None:
        """Add a download task to the box download manager."""
        entry = hass.config_entries.async_get_entry(call.data[ATTR_CONFIG_ENTRY_ID])
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="entry_not_loaded"
            )
        router: FreeboxRouter = entry.runtime_data
        try:
            await router.features.async_add_download(call.data[ATTR_URL])
        except FREEBOX_ERRORS as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="action_failed",
                translation_placeholders={"error": str(err)},
            ) from err

    hass.services.async_register(DOMAIN, SERVICE_REBOOT, async_reboot)
    hass.services.async_register(
        DOMAIN, SERVICE_ADD_DOWNLOAD, async_add_download, schema=ADD_DOWNLOAD_SCHEMA
    )
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: FreeboxConfigEntry) -> bool:
    """Refuse a 1.x entry (minor version below 4); accept any newer one.

    Only 2.0-2.1 rewrote 1.x unique IDs: loading one now would duplicate every
    entity, so it stays in "migration error" with a repair issue.
    """
    if (
        entry.version == CONFIG_ENTRY_VERSION
        and entry.minor_version >= CONFIG_ENTRY_MINOR_VERSION
    ):
        return True
    _LOGGER.error(
        "Freebox entry %s was created by version 1.x and can no longer be "
        "migrated: install version 2.1, start Home Assistant once, then upgrade; "
        "or delete the entry and add the Freebox again",
        entry.title,
    )
    ir.async_create_issue(
        hass,
        DOMAIN,
        f"legacy_entry_{entry.entry_id}",
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key="legacy_entry",
        translation_placeholders={"host": str(entry.data.get(CONF_HOST, entry.title))},
    )
    return False


def _setup_error(
    err: BaseException, host: str, port: int
) -> ConfigEntryAuthFailed | ConfigEntryNotReady | None:
    """Home Assistant error for a failed connection; None: an unexpected error.

    Only a missing or refused token needs the user (reauthentication); other
    login refusals (rate limit...) and network errors are retried.
    """
    if isinstance(err, (AppTokenMissingError, FreeboxAuthError)) or (
        isinstance(err, AuthorizationError) and is_token_refused(err)
    ):
        return ConfigEntryAuthFailed(
            translation_domain=DOMAIN,
            translation_key="auth_failed",
            translation_placeholders={"host": host, "error": str(err)},
        )
    if isinstance(err, (InvalidTokenError, FreeboxUnreachableError, *FREEBOX_ERRORS)):
        return ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="cannot_connect",
            translation_placeholders={
                "host": host,
                "port": str(port),
                "error": str(err),
            },
        )
    return None


async def async_setup_entry(hass: HomeAssistant, entry: FreeboxConfigEntry) -> bool:
    """Connect to the Freebox, run the first poll and set up the platforms."""
    host = entry.data[CONF_HOST]
    port = entry.data[CONF_PORT]
    options = sanitize_options(entry.options)

    api = await get_api(hass, host, entry.data.get(CONF_REGISTRATION_NAME))
    try:
        # No token request here: nobody watches the box panel. Reauth does it.
        await async_open_freebox(hass, api, host, port, request_token=False)
        await async_secure_token(hass, api)
        freebox_config = await async_get_system_config(api)
        router = FreeboxRouter(hass, entry, api, freebox_config, options)
        await router.async_setup(freebox_config)
    except BaseException as err:
        await async_close_api(api)
        if (setup_error := _setup_error(err, host, port)) is not None:
            raise setup_error from err
        raise

    _LOGGER.info(
        "Connected to %s (%s) at %s:%s", router.name, router.model_id, host, port
    )
    entry.runtime_data = router
    try:
        router.async_register_device()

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
    except BaseException:
        try:
            await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        except Exception:
            _LOGGER.exception("Error unloading partially set up Freebox platforms")
        try:
            await router.close()
        except Exception:
            _LOGGER.exception("Error closing Freebox after setup failed")
        raise
    return True


async def _async_setup_scheduled_reboot(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    router: FreeboxRouter,
    options: FreeboxOptions,
) -> None:
    """Reboot the box every ``reboot_interval_days`` days at ``reboot_time`` (local).

    The last reboot date is persisted: restarts neither postpone nor skip one.
    Enabling the schedule makes today day 0.
    """
    store: Store[dict[str, str]] = Store(
        hass, REBOOT_STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.reboot"
    )
    if options.reboot_interval_days <= 0:
        # Re-enabling then starts at day 0, not with a reboot the same night.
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
    """Forget the reboot schedule, the refused events and the token.

    Re-adding the box then requests a fresh token.
    """
    await Store(
        hass, REBOOT_STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.reboot"
    ).async_remove()
    await events_store(hass, entry.entry_id).async_remove()
    await async_remove_token(hass, entry.data[CONF_HOST])


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: FreeboxConfigEntry, device: DeviceEntry
) -> bool:
    """Allow deleting only devices the box no longer reports (others come back)."""
    return not entry.runtime_data.reports_device(device)
