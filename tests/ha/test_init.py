"""Setup, unload, migration, scheduled reboot and removal of a config entry."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

from custom_components.freebox_home import async_remove_config_entry_device
from custom_components.freebox_home.const import (
    DISK_PARTITION_SENSORS,
    DOMAIN,
    SERVICE_REBOOT,
)
from custom_components.freebox_home.migration import DISK_SENSOR_KEY
from custom_components.freebox_home.open_helper import AppTokenMissingError
from custom_components.freebox_home.router import token_path
from custom_components.freebox_home.validation import (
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
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.util import dt as dt_util

from .const import ALARM_ID, HOST, MAC, PIR_ID, PORT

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


async def test_unique_id_migration(hass: HomeAssistant, mock_api: MagicMock) -> None:
    """Version 1.1 unique IDs are rewritten, keeping each entity_id."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=HOST,
        data={CONF_HOST: HOST, CONF_PORT: PORT},
        version=1,
        minor_version=1,
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    old = {
        "sensor.down": ("sensor", f"{MAC} Freebox download speed {MAC}"),
        "sensor.hdd": ("sensor", f"{MAC} Freebox Disque dur {MAC}"),
        "switch.wifi": ("switch", f"{MAC} Freebox WiFi"),
        "sensor.kept": ("sensor", f"{MAC} fan0_speed"),
        # its new unique ID is already taken: left alone
        "sensor.clash": ("sensor", f"{MAC} Freebox upload speed {MAC}"),
        "sensor.taken": ("sensor", f"{MAC} rate_up"),
    }
    for entity_id, (domain, unique_id) in old.items():
        registry.async_get_or_create(
            domain,
            DOMAIN,
            unique_id,
            config_entry=entry,
            suggested_object_id=entity_id.split(".")[1],
        )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    def unique_id(entity_id: str) -> str | None:
        entity = registry.async_get(entity_id)
        return None if entity is None else entity.unique_id

    assert unique_id("sensor.down") == f"{MAC} rate_down"
    assert unique_id("sensor.hdd") == f"{MAC} temp_hdd"
    assert unique_id("switch.wifi") == f"{MAC} wifi"
    assert unique_id("sensor.kept") == f"{MAC} fan0_speed"
    assert unique_id("sensor.clash") == f"{MAC} Freebox upload speed {MAC}"
    assert entry.minor_version == 4
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_device_identifier_migration(
    hass: HomeAssistant, mock_api: MagicMock
) -> None:
    """Node and disk devices get identifiers scoped to the box, keeping their entities."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=HOST,
        data={CONF_HOST: HOST, CONF_PORT: PORT},
        version=1,
        minor_version=3,
    )
    entry.add_to_hass(hass)
    devices = dr.async_get(hass)
    entities = er.async_get(hass)

    def device(ident: object) -> dr.DeviceEntry:
        return devices.async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={(DOMAIN, ident)}
        )

    def entity(domain: str, unique_id: str, on: dr.DeviceEntry) -> None:
        entities.async_get_or_create(
            domain, DOMAIN, unique_id, config_entry=entry, device_id=on.id
        )

    # Disk devices are told apart by the key of their sensors
    assert {d.key for d in DISK_PARTITION_SENSORS} == {DISK_SENSOR_KEY}
    alarm = device(ALARM_ID)  # a number, as before 2.0
    disk = device("1000")  # a string, as in the development step 3
    entity("sensor", f"{MAC} partition_free_space 1000 2", disk)
    # A node and a disk sharing an id: the node keeps the device
    shared = device("42")
    entity("sensor", f"{MAC} partition_free_space 42 1", shared)
    entity("sensor", f"{MAC} battery 42 7", shared)
    no_entity = device("999")
    # The scoped identifier is already taken: left alone
    clash = device(PIR_ID)
    device(f"{MAC}-node_{PIR_ID}")

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    def identifiers(dev: dr.DeviceEntry) -> set[tuple[str, object]]:
        return devices.async_get(dev.id).identifiers

    assert identifiers(alarm) == {(DOMAIN, f"{MAC}-node_{ALARM_ID}")}
    assert identifiers(disk) == {(DOMAIN, f"{MAC}-disk_1000")}
    assert identifiers(shared) == {(DOMAIN, f"{MAC}-node_42")}
    assert identifiers(no_entity) == {(DOMAIN, f"{MAC}-node_999")}
    assert identifiers(clash) == {(DOMAIN, PIR_ID)}
    # The platforms found the migrated devices instead of creating new ones
    alarm_entity = entities.async_get("alarm_control_panel.alarme")
    assert alarm_entity.device_id == alarm.id
    disk_entity = entities.async_get_entity_id(
        "sensor", DOMAIN, f"{MAC} partition_free_space 1000 2"
    )
    assert entities.async_get(disk_entity).device_id == disk.id
    assert entry.minor_version == 4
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
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Deleting the entry deletes its application token."""
    token = token_path(hass, HOST)
    token.parent.mkdir(parents=True, exist_ok=True)
    token.write_text("{}")
    assert await hass.config_entries.async_remove(init_integration.entry_id)
    await hass.async_block_till_done()
    assert not token.exists()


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
