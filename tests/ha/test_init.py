"""Setup, unload, legacy entries, scheduled reboot and removal of a config entry."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.freebox_home import async_remove_config_entry_device
from custom_components.freebox_home.box.api import token_path
from custom_components.freebox_home.box.open_helper import AppTokenMissingError
from custom_components.freebox_home.const import DOMAIN, SERVICE_REBOOT
from custom_components.freebox_home.logic.validation import (
    CONF_REBOOT_INTERVAL_DAYS,
    CONF_REBOOT_TIME,
)
from freebox_api.exceptions import AuthorizationError, HttpRequestError
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.util import dt as dt_util

from .const import HOST, MAC, PORT

REFUSED_TOKEN = AuthorizationError(
    'Starting session failed (APIResponse: {"success": false, '
    '"error_code": "invalid_token"})'
)
RATE_LIMITED = AuthorizationError(
    'Starting session failed (APIResponse: {"success": false, '
    '"error_code": "ratelimited"})'
)


async def test_setup_unload(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """The entry loads, registers the router device and unloads."""
    assert init_integration.state is ConfigEntryState.LOADED
    mock_api.open_setup.assert_awaited_once()
    assert mock_api.open_setup.await_args.kwargs == {"request_token": False}
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, MAC), init_integration.entry_id
    )
    assert device is not None
    assert device.name == "Freebox Delta"
    assert device.model == "Freebox Delta"
    assert device.model_id == "fbxgw7-r1/full"
    assert device.sw_version == "4.9.0"
    assert device.configuration_url == f"https://{HOST}:{PORT}/"

    assert await hass.config_entries.async_unload(init_integration.entry_id)
    assert init_integration.state is ConfigEntryState.NOT_LOADED


async def test_setup_failure_after_open_closes_api(
    hass: HomeAssistant,
    mock_api: MagicMock,
    config_entry: MockConfigEntry,
) -> None:
    """A failure after opening closes the API and its background work."""
    with (
        patch.object(
            hass.config_entries,
            "async_forward_entry_setups",
            AsyncMock(side_effect=RuntimeError("setup failed")),
        ),
        patch(
            "custom_components.freebox_home.box.router.async_close_api",
            AsyncMock(),
        ) as close_api,
    ):
        assert not await hass.config_entries.async_setup(config_entry.entry_id)

    close_api.assert_awaited_once_with(mock_api)
    assert config_entry.state is ConfigEntryState.SETUP_ERROR


async def test_setup_failure_cleanup_errors_logged(
    hass: HomeAssistant,
    mock_api: MagicMock,
    config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Errors while cleaning up a failed setup are logged; the setup error wins."""
    with (
        patch.object(
            hass.config_entries,
            "async_forward_entry_setups",
            AsyncMock(side_effect=RuntimeError("setup failed")),
        ),
        patch.object(
            hass.config_entries,
            "async_unload_platforms",
            AsyncMock(side_effect=RuntimeError("unload failed")),
        ),
        patch(
            "custom_components.freebox_home.box.router.async_close_api",
            AsyncMock(side_effect=RuntimeError("close failed")),
        ),
    ):
        assert not await hass.config_entries.async_setup(config_entry.entry_id)

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    assert "Error unloading partially set up Freebox platforms" in caplog.text
    assert "Error closing Freebox after setup failed" in caplog.text


@pytest.mark.parametrize(
    ("open_error", "config_error", "state"),
    [
        (AppTokenMissingError("no token"), None, ConfigEntryState.SETUP_ERROR),
        (REFUSED_TOKEN, None, ConfigEntryState.SETUP_ERROR),
        (None, REFUSED_TOKEN, ConfigEntryState.SETUP_ERROR),
        (RATE_LIMITED, None, ConfigEntryState.SETUP_RETRY),
        (None, RATE_LIMITED, ConfigEntryState.SETUP_RETRY),
        (HttpRequestError("down"), None, ConfigEntryState.SETUP_RETRY),
        (None, HttpRequestError("down"), ConfigEntryState.SETUP_RETRY),
        (None, TimeoutError(), ConfigEntryState.SETUP_RETRY),
        (None, ValueError("no success"), ConfigEntryState.SETUP_RETRY),
        (RuntimeError("bug"), None, ConfigEntryState.SETUP_ERROR),
    ],
)
async def test_setup_errors(
    hass: HomeAssistant,
    mock_api: MagicMock,
    config_entry: MockConfigEntry,
    open_error: Exception | None,
    config_error: Exception | None,
    state: ConfigEntryState,
) -> None:
    """A refused token asks for reauthentication; a box down is retried."""
    mock_api.open_setup.side_effect = open_error
    mock_api.system.get_config.side_effect = config_error
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is state
    reauth = any(
        flow["context"]["source"] == SOURCE_REAUTH
        for flow in hass.config_entries.flow.async_progress()
    )
    expect_reauth = state is ConfigEntryState.SETUP_ERROR and not isinstance(
        open_error, RuntimeError
    )
    assert reauth is expect_reauth


@pytest.mark.parametrize("config", [{}, {"mac": ""}, ["not", "a", "mapping"]])
async def test_setup_garbage_answer(
    hass: HomeAssistant,
    mock_api: MagicMock,
    config_entry: MockConfigEntry,
    config: Any,
) -> None:
    """An answer without MAC address is retried."""
    mock_api.system.get_config.return_value = config
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.parametrize("minor_version", [1, 2, 3])
async def test_legacy_entry_refused(
    hass: HomeAssistant, mock_api: MagicMock, minor_version: int
) -> None:
    """An entry of 1.x is no longer migrated: refused, with a repair issue."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=HOST,
        data={CONF_HOST: HOST, CONF_PORT: PORT},
        version=1,
        minor_version=minor_version,
    )
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.MIGRATION_ERROR
    assert entry.minor_version == minor_version
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"legacy_entry_{entry.entry_id}")
    assert issue.translation_key == "legacy_entry"
    assert issue.translation_placeholders == {"host": HOST}
    mock_api.open_setup.assert_not_awaited()  # never logged in


async def test_newer_minor_version_accepted(
    hass: HomeAssistant, mock_api: MagicMock
) -> None:
    """A newer minor version (a later downgrade) loads as is."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=HOST,
        data={CONF_HOST: HOST, CONF_PORT: PORT},
        version=1,
        minor_version=5,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED
    assert await hass.config_entries.async_unload(entry.entry_id)


def _reboot_entry(hass: HomeAssistant, days: int) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=HOST,
        data={CONF_HOST: HOST, CONF_PORT: PORT},
        options={CONF_REBOOT_INTERVAL_DAYS: days, CONF_REBOOT_TIME: "03:00"},
        minor_version=4,
    )
    entry.add_to_hass(hass)
    return entry


def _local(day: int, hour: int) -> datetime:
    return datetime(2026, 12, day, hour, 0, 0, tzinfo=dt_util.get_default_time_zone())


async def test_scheduled_reboot(
    hass: HomeAssistant,
    mock_api: MagicMock,
    hass_storage: dict[str, Any],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Every N days at the set time, counted from the stored last reboot."""
    freezer.move_to(_local(10, 12))
    entry = _reboot_entry(hass, 2)
    hass_storage[f"{DOMAIN}.{entry.entry_id}.reboot"] = {
        "version": 1,
        "key": f"{DOMAIN}.{entry.entry_id}.reboot",
        "data": {"last_reboot": "2026-12-10"},
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # 11th: one day after the last reboot, not due
    freezer.move_to(_local(11, 3))
    async_fire_time_changed(hass, _local(11, 3))
    await hass.async_block_till_done()
    mock_api.system.reboot.assert_not_awaited()

    # 12th: due
    freezer.move_to(_local(12, 3))
    async_fire_time_changed(hass, _local(12, 3))
    await hass.async_block_till_done()
    mock_api.system.reboot.assert_awaited_once()

    # 14th: due again; a failure is logged, not retried the next day
    mock_api.system.reboot.side_effect = HttpRequestError("down")
    freezer.move_to(_local(14, 3))
    async_fire_time_changed(hass, _local(14, 3))
    await hass.async_block_till_done()
    assert mock_api.system.reboot.await_count == 2
    freezer.move_to(_local(15, 3))
    async_fire_time_changed(hass, _local(15, 3))
    await hass.async_block_till_done()
    assert mock_api.system.reboot.await_count == 2
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_scheduled_reboot_first_day(
    hass: HomeAssistant,
    mock_api: MagicMock,
    hass_storage: dict[str, Any],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Enabling the schedule makes today day 0; disabling it forgets it."""
    freezer.move_to(_local(10, 12))
    entry = _reboot_entry(hass, 1)
    key = f"{DOMAIN}.{entry.entry_id}.reboot"
    hass_storage[key] = {"version": 1, "key": key, "data": {"last_reboot": "bad"}}
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=20))  # let the store write
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass_storage[key]["data"] == {"last_reboot": "2026-12-10"}

    # Disabled from the options: the entry reloads and forgets the date
    hass.config_entries.async_update_entry(
        entry, options={CONF_REBOOT_INTERVAL_DAYS: 0, CONF_REBOOT_TIME: "03:00"}
    )
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert key not in hass_storage
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_remove_entry(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    hass_storage: dict[str, Any],
) -> None:
    """Deleting the entry deletes its application token and its refused events."""
    token = token_path(hass, HOST)
    token.parent.mkdir(parents=True, exist_ok=True)
    token.write_text("{}")
    key = f"{DOMAIN}.{init_integration.entry_id}.events"
    hass_storage[key] = {"version": 1, "key": key, "data": {}}
    assert await hass.config_entries.async_remove(init_integration.entry_id)
    await hass.async_block_till_done()
    assert not token.exists()
    assert key not in hass_storage


async def test_stale_devices(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Only devices the box no longer reports can be deleted."""
    registry = dr.async_get(hass)
    entry_id = init_integration.entry_id

    def device(**kwargs: Any) -> dr.DeviceEntry:
        return registry.async_get_or_create(config_entry_id=entry_id, **kwargs)

    router = registry.async_get_device_by_identifier((DOMAIN, MAC), entry_id)
    node = device(identifiers={(DOMAIN, f"{MAC}-node_3")})
    disk = device(identifiers={(DOMAIN, f"{MAC}-disk_1000")})
    host = device(connections={(dr.CONNECTION_NETWORK_MAC, "11:22:33:44:55:66")})
    gone_node = device(identifiers={(DOMAIN, f"{MAC}-node_999")})
    # an id the box reports, but of another kind: a node, not a disk
    wrong_kind = device(identifiers={(DOMAIN, f"{MAC}-disk_3")})
    gone_host = device(connections={(dr.CONNECTION_NETWORK_MAC, "de:ad:00:00:00:00")})

    for kept in (router, node, disk, host):
        assert not await async_remove_config_entry_device(hass, init_integration, kept)
    for stale in (gone_node, wrong_kind, gone_host):
        assert await async_remove_config_entry_device(hass, init_integration, stale)


async def test_deprecated_reboot_action(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """The reboot action still works and raises a repair issue."""
    # A second entry that is not loaded is skipped
    MockConfigEntry(domain=DOMAIN, unique_id="other").add_to_hass(hass)
    await hass.services.async_call(DOMAIN, SERVICE_REBOOT, blocking=True)
    mock_api.system.reboot.assert_awaited_once()
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "deprecated_reboot_service")
    assert issue is not None
    assert issue.breaks_in_ha_version == "2027.6.0"

    mock_api.system.reboot.side_effect = HttpRequestError("down")
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(DOMAIN, SERVICE_REBOOT, blocking=True)
    assert err.value.translation_key == "action_failed"


async def test_close_on_stop(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Home Assistant stopping logs out from the box."""
    session = MagicMock(closed=False)
    session.close = MagicMock(side_effect=_async_none)
    mock_api._session = session
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    session.close.assert_called_once()


async def _async_none(*args: Any, **kwargs: Any) -> None:
    return None
