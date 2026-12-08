"""Freebox Home integration for Home Assistant.

Follows a Freebox (router, connected hosts, storage, Freebox Home devices)
through its WebSocket events and per-group polling, and optionally reboots it
on a schedule.
"""

from __future__ import annotations

from datetime import date, datetime
import logging

from freebox_api.exceptions import AuthorizationError, InvalidTokenError
import voluptuous as vol

from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .const import DOMAIN, PLATFORMS, SERVICE_REBOOT
from .open_helper import async_open_freebox
from .router import (
    FREEBOX_ERRORS,
    FreeboxAuthFailed,
    FreeboxConfigEntry,
    FreeboxRouter,
    FreeboxUnreachable,
    async_close_api,
    async_secure_token,
    get_api,
)
from .utilities import is_reboot_due
from .validation import FreeboxOptions, sanitize_options, validate_port

_LOGGER = logging.getLogger(__name__)

# Legacy YAML configuration: imported into a config entry, then deprecated.
FREEBOX_SCHEMA = vol.Schema(
    {vol.Required(CONF_HOST): cv.string, vol.Required(CONF_PORT): validate_port}
)

CONFIG_SCHEMA = vol.Schema(
    vol.All(
        cv.deprecated(DOMAIN),
        {DOMAIN: vol.Schema(vol.All(cv.ensure_list, [FREEBOX_SCHEMA]))},
    ),
    extra=vol.ALLOW_EXTRA,
)

REBOOT_STORE_VERSION = 1


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Import legacy YAML configuration and register the domain services."""
    for entry_config in config.get(DOMAIN, []):
        hass.async_create_task(
            hass.config_entries.flow.async_init(
                DOMAIN, context={"source": SOURCE_IMPORT}, data=entry_config
            )
        )

    async def async_reboot(call: ServiceCall) -> None:
        """Deprecated service: reboot every configured Freebox."""
        _LOGGER.warning(
            "The '%s.%s' service is deprecated: use the 'Reboot Freebox' button instead",
            DOMAIN,
            SERVICE_REBOOT,
        )
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.state is ConfigEntryState.LOADED:
                await entry.runtime_data.reboot()

    hass.services.async_register(DOMAIN, SERVICE_REBOOT, async_reboot)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FreeboxConfigEntry) -> bool:
    """Connect to the Freebox, run the first poll and set up the platforms."""
    host = entry.data[CONF_HOST]
    port = entry.data[CONF_PORT]
    options = sanitize_options(entry.options)

    api = await get_api(hass, host)
    try:
        # Never ask for a new token here: it would show a request on the box
        # front panel nobody is waiting for. Reauthentication does it.
        await async_open_freebox(hass, api, host, port, request_token=False)
        await async_secure_token(hass, api)
        freebox_config = await api.system.get_config()
        router = FreeboxRouter(hass, entry, api, freebox_config, options)
        await router.async_setup()
    except BaseException as err:
        # Never leak the HTTP session, whatever happened
        await async_close_api(api)
        if isinstance(err, (AuthorizationError, FreeboxAuthFailed)):
            raise ConfigEntryAuthFailed(
                f"Freebox at {host} refused the application: {err}"
            ) from err
        if isinstance(err, (InvalidTokenError, FreeboxUnreachable, *FREEBOX_ERRORS)):
            raise ConfigEntryNotReady(
                f"Freebox at {host}:{port} not ready: {err}"
            ) from err
        raise

    _LOGGER.info(
        "Connected to %s (%s) at %s:%s", router.name, router.model_id, host, port
    )
    entry.runtime_data = router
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
    return True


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
    if options.reboot_interval_days <= 0:
        return

    store: Store[dict[str, str]] = Store(
        hass, REBOOT_STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.reboot"
    )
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
    """Forget the reboot schedule of a deleted entry."""
    await Store(
        hass, REBOOT_STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.reboot"
    ).async_remove()
