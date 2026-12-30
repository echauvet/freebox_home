"""Config, reauthentication, reconfiguration, discovery and options flows."""

from __future__ import annotations

from ipaddress import ip_address
from pathlib import Path
from unittest.mock import MagicMock

from custom_components.freebox_home.api import (
    AuthorizationError,
    HttpRequestError,
    InvalidTokenError,
)
from custom_components.freebox_home.box.connect import token_path
from custom_components.freebox_home.config_flow import (
    API_VERSION_URL,
    SECTION_FAST_REFRESH,
    SECTION_POLLING,
    SECTION_SCHEDULED_REBOOT,
)
from custom_components.freebox_home.const import CONF_REGISTRATION_NAME, DOMAIN
from custom_components.freebox_home.logic.validation import (
    CONF_ALARM_CODE,
    CONF_AUTO_REBOOT,
    CONF_POLL_HOME_INTERVAL,
    CONF_REBOOT_INTERVAL_DAYS,
    CONF_REBOOT_TIME,
    CONF_TEMP_REFRESH_DURATION,
    CONF_TEMP_REFRESH_INTERVAL,
    POLLING_OPTIONS,
)
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .const import HOST, PORT

REFUSED_TOKEN = AuthorizationError("Invalid token", "invalid_token")


def _zeroconf(properties: dict[str, str]) -> ZeroconfServiceInfo:
    """Discovery of a box announcing ``properties``."""
    return ZeroconfServiceInfo(
        ip_address=ip_address("192.168.1.254"),
        ip_addresses=[ip_address("192.168.1.254")],
        hostname="Freebox-Server.local.",
        name="Freebox Server._fbx-api._tcp.local.",
        port=80,
        type="_fbx-api._tcp.local.",
        properties=properties,
    )


async def _start_user_flow(hass: HomeAssistant) -> dict:
    """Submit host and port: the link form is shown."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    # The help text gets its URL from a placeholder (hassfest forbids URLs)
    assert result["description_placeholders"] == {"api_version_url": API_VERSION_URL}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: f" {HOST} ", CONF_PORT: PORT}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "link"
    return result


async def test_user_flow(hass: HomeAssistant, mock_api: MagicMock) -> None:
    """Host, link (registration name), permissions, then the entry."""
    result = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_REGISTRATION_NAME: " Maison "}
    )
    # The Delta has home automation: permissions are checked
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == HOST
    assert result["data"] == {
        CONF_HOST: HOST,
        CONF_PORT: PORT,
        CONF_REGISTRATION_NAME: "Maison",
    }
    assert result["result"].unique_id == HOST
    assert mock_api.registration_name == "Maison"
    mock_api.get_permissions.assert_awaited()


async def test_user_flow_without_home_automation(
    hass: HomeAssistant, mock_api: MagicMock
) -> None:
    """A box without home automation skips the permissions step."""
    mock_api.system.get_config.return_value = {
        "mac": "00:00:00:00:00:01",
        "model_info": {"has_home_automation": False},
    }
    result = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_REGISTRATION_NAME: "  "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_HOST: HOST, CONF_PORT: PORT}
    mock_api.get_permissions.assert_not_awaited()


async def test_user_flow_home_automation_flag_missing(
    hass: HomeAssistant, mock_api: MagicMock
) -> None:
    """Without the flag (old firmware) home automation is assumed, as at setup."""
    mock_api.system.get_config.return_value = {
        "mac": "00:00:00:00:00:01",
        "model_info": {},
    }
    result = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_REGISTRATION_NAME: "Maison"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    mock_api.get_permissions.assert_awaited()


async def test_user_invalid_host(hass: HomeAssistant, mock_api: MagicMock) -> None:
    """A host with invalid characters is refused; a valid one then succeeds."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "bad host!", CONF_PORT: PORT}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_HOST: "invalid_host"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: PORT}
    )
    assert result["step_id"] == "link"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_REGISTRATION_NAME: "Maison"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_already_configured(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> None:
    """The same host cannot be added twice."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: PORT}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (InvalidTokenError("bad descriptor"), "invalid_token"),
        (AuthorizationError("Authorization denied"), "register_failed"),
        (HttpRequestError("unreachable"), "cannot_connect"),
        (TimeoutError(), "cannot_connect"),
        (ValueError("bug"), "unknown"),
    ],
)
async def test_link_errors(
    hass: HomeAssistant, mock_api: MagicMock, error: Exception, key: str
) -> None:
    """Opening errors are shown on the link form, which can be submitted again."""
    result = await _start_user_flow(hass)
    mock_api.open_flow.side_effect = error
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_REGISTRATION_NAME: "Maison"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "link"
    assert result["errors"] == {"base": key}

    mock_api.open_flow.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_REGISTRATION_NAME: "Maison"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_link_refused_token_removed(
    hass: HomeAssistant, mock_api: MagicMock
) -> None:
    """A saved token the box refuses is deleted: the next try asks a new one."""
    token = token_path(hass, HOST)
    token.parent.mkdir(parents=True, exist_ok=True)
    token.write_text("{}")
    result = await _start_user_flow(hass)
    mock_api.system.get_config.side_effect = REFUSED_TOKEN
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_REGISTRATION_NAME: "Maison"}
    )
    assert result["errors"] == {"base": "register_failed"}
    assert not token.exists()


async def test_link_secure_error_closes_api(
    hass: HomeAssistant, mock_api: MagicMock
) -> None:
    """A failure after opening still closes the session."""
    session = MagicMock(closed=False)
    session.close = MagicMock(side_effect=_async_none)
    mock_api.session = session
    result = await _start_user_flow(hass)
    mock_api.token_file = "/nonexistent/dir/token.conf"
    mock_api.open_flow.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_REGISTRATION_NAME: "Maison"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    session.close.assert_called()


async def _async_none(*args, **kwargs) -> None:
    return None


@pytest.mark.parametrize(
    ("permissions", "error"),
    [
        ({"camera": True, "settings": True}, "home_permission"),
        ({"home": True, "settings": True}, "camera_permission"),
        ({"home": True, "camera": True}, "settings_permission"),
        (None, "home_permission"),
    ],
)
async def test_permissions_missing(
    hass: HomeAssistant,
    mock_api: MagicMock,
    permissions: dict | None,
    error: str,
) -> None:
    """Each missing permission is reported, then the step can be retried."""
    mock_api.get_permissions.return_value = permissions
    result = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_REGISTRATION_NAME: "Maison"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "permissions"
    assert result["errors"] == {"base": error}

    mock_api.get_permissions.return_value = {
        "home": True,
        "camera": True,
        "settings": True,
    }
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_permissions_error(hass: HomeAssistant, mock_api: MagicMock) -> None:
    """A box that stops answering at the permissions step, then answers again."""
    result = await _start_user_flow(hass)
    mock_api.get_permissions.side_effect = HttpRequestError("gone")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_REGISTRATION_NAME: "Maison"}
    )
    assert result["step_id"] == "permissions"
    assert result["errors"] == {"base": "cannot_connect"}

    # The box answers again: the step is retried and the entry created
    mock_api.get_permissions.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_reauth(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Reauthentication drops the old token and asks for a new one."""
    token = token_path(hass, HOST)
    token.parent.mkdir(parents=True, exist_ok=True)
    token.write_text("{}")
    result = await config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["description_placeholders"]["host"] == HOST

    mock_api.open_flow.side_effect = AuthorizationError("Authorization denied")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "register_failed"}
    assert not token.exists()

    mock_api.open_flow.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    mock_api.open_flow.assert_awaited()
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_zeroconf_new(hass: HomeAssistant, mock_api: MagicMock) -> None:
    """A discovered box goes straight to the link step."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_ZEROCONF},
        data=_zeroconf({"api_domain": HOST, "https_port": "35000"}),
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "link"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_REGISTRATION_NAME: "Maison"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_PORT] == 35000


async def test_zeroconf_updates_port(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> None:
    """A configured box announcing another port: the entry follows it."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_ZEROCONF},
        data=_zeroconf({"api_domain": HOST, "https_port": "35000"}),
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert config_entry.data[CONF_PORT] == 35000


@pytest.mark.parametrize(
    "properties",
    [{}, {"api_domain": HOST}, {"api_domain": HOST, "https_port": "abc"}],
)
async def test_zeroconf_not_supported(
    hass: HomeAssistant, mock_api: MagicMock, properties: dict[str, str]
) -> None:
    """A box without remote access domain or port cannot be set up."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=_zeroconf(properties)
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_supported"


async def test_reconfigure(
    hass: HomeAssistant,
    mock_api: MagicMock,
    config_entry: MockConfigEntry,
    config_dir: Path,
) -> None:
    """A new host: the token is copied, the entry updated and reloaded."""
    old_token = token_path(hass, HOST)
    old_token.parent.mkdir(parents=True, exist_ok=True)
    old_token.write_text('{"app_token": "secret"}')
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "new.fbxos.fr", CONF_PORT: 8443}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_HOST] == "new.fbxos.fr"
    assert config_entry.data[CONF_PORT] == 8443
    assert config_entry.unique_id == "new.fbxos.fr"
    assert config_entry.title == "new.fbxos.fr"
    assert token_path(hass, "new.fbxos.fr").read_text() == '{"app_token": "secret"}'
    assert not old_token.exists()  # nothing left once the entry is deleted
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_reconfigure_checks_the_box(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> None:
    """The new address is asked before it is saved; a refused token copy goes."""
    old_token, new_token = token_path(hass, HOST), token_path(hass, "new.fbxos.fr")
    old_token.parent.mkdir(parents=True, exist_ok=True)
    old_token.write_text("current")
    new_token.write_text("revoked")
    result = await config_entry.start_reconfigure_flow(hass)

    mock_api.system.get_config.side_effect = TimeoutError
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "new.fbxos.fr", CONF_PORT: 1}
    )
    assert result["errors"] == {"base": "cannot_connect"}
    assert config_entry.data == {CONF_HOST: HOST, CONF_PORT: PORT}
    assert new_token.exists()

    # A token copied for an address that does not work is not left behind
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "wrong.fbxos.fr", CONF_PORT: PORT}
    )
    assert result["errors"] == {"base": "cannot_connect"}
    assert not token_path(hass, "wrong.fbxos.fr").exists()

    mock_api.system.get_config.side_effect = REFUSED_TOKEN
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "new.fbxos.fr", CONF_PORT: PORT}
    )
    assert result["errors"] == {"base": "register_failed"}
    assert not new_token.exists()

    # The token of the entry itself is left to the reauthentication
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: 8443}
    )
    assert result["errors"] == {"base": "register_failed"}
    assert old_token.read_text() == "current"


async def test_reconfigure_same_token_file(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Another spelling of the host shares its token file, which must stay."""
    token = token_path(hass, HOST)
    token.parent.mkdir(parents=True, exist_ok=True)
    token.write_text("current")
    result = await config_entry.start_reconfigure_flow(hass)
    user_input = {CONF_HOST: HOST.upper(), CONF_PORT: PORT}
    assert HOST.upper() != HOST

    mock_api.system.get_config.side_effect = REFUSED_TOKEN
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )
    assert result["errors"] == {"base": "register_failed"}
    assert token.exists()

    mock_api.system.get_config.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )
    assert result["reason"] == "reconfigure_successful"
    assert token.read_text() == "current"
    await hass.async_block_till_done()


async def test_reconfigure_other_box(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """The entry does not move to another Freebox: its entities would be lost."""
    result = await init_integration.start_reconfigure_flow(hass)
    config = mock_api.system.get_config.return_value
    mock_api.system.get_config.return_value = {**config, "mac": "00:00:00:00:00:01"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "other.fbxos.fr", CONF_PORT: PORT}
    )
    assert result["reason"] == "wrong_freebox"
    assert init_integration.data[CONF_HOST] == HOST


async def test_reconfigure_reloads_once(
    hass: HomeAssistant, init_integration: MockConfigEntry, mock_api: MagicMock
) -> None:
    """Each reload reads everything from the box again: one is enough."""
    result = await init_integration.start_reconfigure_flow(hass)
    mock_api.lan.get_hosts_list.reset_mock()
    await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: 8443}
    )
    await hass.async_block_till_done()
    mock_api.lan.get_hosts_list.assert_awaited_once()


async def test_reconfigure_errors(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Invalid host, host of another entry, then a box that does not answer."""
    MockConfigEntry(
        domain=DOMAIN, unique_id="other.fbxos.fr", data={CONF_HOST: "other.fbxos.fr"}
    ).add_to_hass(hass)
    result = await config_entry.start_reconfigure_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "bad host!", CONF_PORT: PORT}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_HOST: "invalid_host"}

    mock_api.open_flow.side_effect = HttpRequestError("unreachable")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: 8443}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "other.fbxos.fr", CONF_PORT: PORT}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options(
    hass: HomeAssistant, mock_api: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Options are grouped in sections, validated and stored flat."""
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    polling = {key: option.default for key, option in POLLING_OPTIONS.items()}
    user_input = {
        CONF_ALARM_CODE: " 1234 ",
        SECTION_POLLING: {**polling, CONF_POLL_HOME_INTERVAL: 10.0},
        SECTION_FAST_REFRESH: {
            CONF_TEMP_REFRESH_INTERVAL: 2,
            CONF_TEMP_REFRESH_DURATION: 60,
        },
        # accepted by the time selector, not by the stored HH:MM format
        SECTION_SCHEDULED_REBOOT: {
            CONF_AUTO_REBOOT: True,
            CONF_REBOOT_INTERVAL_DAYS: 7,
            CONF_REBOOT_TIME: "4:5",
        },
    }
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_time"}

    user_input[SECTION_SCHEDULED_REBOOT][CONF_REBOOT_TIME] = "04:30:00"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {
        **polling,
        CONF_POLL_HOME_INTERVAL: 10,
        CONF_TEMP_REFRESH_INTERVAL: 2,
        CONF_TEMP_REFRESH_DURATION: 60,
        CONF_AUTO_REBOOT: True,
        CONF_REBOOT_INTERVAL_DAYS: 7,
        CONF_REBOOT_TIME: "04:30",
        CONF_ALARM_CODE: "1234",
    }
    assert type(config_entry.options[CONF_POLL_HOME_INTERVAL]) is int
    # Saving reloads the entry: let it finish
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_options_reload(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Saved options apply at once: the entry is reloaded."""
    router = init_integration.runtime_data
    result = await hass.config_entries.options.async_init(init_integration.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_ALARM_CODE: "1234",
            SECTION_POLLING: {},
            SECTION_FAST_REFRESH: {},
            SECTION_SCHEDULED_REBOOT: {},
        },
    )
    await hass.async_block_till_done()
    assert init_integration.runtime_data is not router
    assert init_integration.runtime_data.options.alarm_code == "1234"
