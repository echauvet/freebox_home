"""Config and options flows for the Freebox Home integration."""

from __future__ import annotations

from collections.abc import Mapping
import logging
import socket
from typing import Any, override

import probatio

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PORT, UnitOfTime
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .api import AuthorizationError, FreeboxClient, InvalidTokenError
from .box.connect import (
    FREEBOX_ERRORS,
    async_close_api,
    async_copy_token,
    async_remove_token,
    async_secure_token,
    get_api,
    get_hosts_list_if_supported,
    token_path,
)
from .box.router import FreeboxConfigEntry
from .box.session import async_open_freebox
from .const import (
    CONF_REGISTRATION_NAME,
    CONFIG_ENTRY_MINOR_VERSION,
    CONFIG_ENTRY_VERSION,
    DOMAIN,
    FreeboxHomeCategory,
)
from .logic.utilities import is_token_refused
from .logic.validation import (
    CONF_ALARM_CODE,
    CONF_AUTO_REBOOT,
    CONF_REBOOT_INTERVAL_DAYS,
    CONF_REBOOT_TIME,
    CONF_TEMP_REFRESH_DURATION,
    CONF_TEMP_REFRESH_INTERVAL,
    DEFAULT_PORT,
    POLLING_OPTIONS,
    PORT_RANGE,
    REBOOT_INTERVAL_RANGE,
    TEMP_REFRESH_DURATION_RANGE,
    TEMP_REFRESH_INTERVAL_RANGE,
    FreeboxOptions,
    sanitize_options,
    validate_host,
    validate_reboot_time,
)

_LOGGER = logging.getLogger(__name__)

# Shows the remote access domain and HTTPS port of the box (user step help)
API_VERSION_URL = "http://mafreebox.freebox.fr/api_version"

# Sections of the options form
SECTION_POLLING = "polling"
SECTION_FAST_REFRESH = "fast_refresh"
SECTION_SCHEDULED_REBOOT = "scheduled_reboot"


def _int_in(bounds: tuple[int, int]) -> probatio.All[int]:
    """Schema of an integer within inclusive ``(min, max)`` bounds."""
    return probatio.All(
        probatio.Coerce(int), probatio.Range(min=bounds[0], max=bounds[1])
    )


class FreeboxFlowHandler(ConfigFlow, domain=DOMAIN):
    """Set up a Freebox: host/port, then authorisation on the box, then permissions."""

    VERSION = CONFIG_ENTRY_VERSION
    MINOR_VERSION = CONFIG_ENTRY_MINOR_VERSION

    def __init__(self) -> None:
        """Initialise the flow."""
        self._host: str = ""
        self._port: int = DEFAULT_PORT
        self._registration_name: str | None = None

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: FreeboxConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return FreeboxOptionsFlowHandler()

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for host and port."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                self._host = validate_host(user_input[CONF_HOST])
            except ValueError:
                errors[CONF_HOST] = "invalid_host"
            else:
                self._port = int(user_input[CONF_PORT])
                await self.async_set_unique_id(self._host)
                self._abort_if_unique_id_configured()
                return await self.async_step_link()

        user_input = user_input or {}
        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_HOST, default=user_input.get(CONF_HOST, "")
                    ): str,
                    probatio.Required(
                        CONF_PORT, default=user_input.get(CONF_PORT, DEFAULT_PORT)
                    ): _int_in(PORT_RANGE),
                }
            ),
            errors=errors,
            description_placeholders={"api_version_url": API_VERSION_URL},
        )

    async def _async_connect(self) -> FreeboxClient:
        """Open an authorised API session (token asked if needed); caller closes it."""
        fbx = await get_api(self.hass, self._host, self._registration_name)
        try:
            await async_open_freebox(self.hass, fbx, self._host, self._port)
            await async_secure_token(self.hass, fbx)
        except BaseException:
            await async_close_api(fbx)
            raise
        return fbx

    @staticmethod
    def _error_key(err: Exception) -> str:
        """Form error (translation key) shown for ``err``."""
        if isinstance(err, InvalidTokenError):
            return "invalid_token"
        if isinstance(err, AuthorizationError):
            return "register_failed"
        if isinstance(err, FREEBOX_ERRORS):  # after the refused logins above
            return "cannot_connect"
        return "unknown"

    async def async_step_link(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Request an app token (accepted on the box) under a Freebox OS name."""
        if user_input is None:
            return self._show_link_form()

        self._registration_name = (
            str(user_input.get(CONF_REGISTRATION_NAME) or "").strip() or None
        )
        try:
            fbx = await self._async_connect()
            try:
                freebox_config = await fbx.system.get_config()
                await get_hosts_list_if_supported(fbx)
            finally:
                await async_close_api(fbx)
        except Exception as err:  # noqa: BLE001 - mapped to a form error
            self._log_error("link", err)
            if isinstance(err, AuthorizationError) and is_token_refused(err):
                # Revoked saved token: drop it so a retry asks the box again.
                await async_remove_token(self.hass, self._host)
            return self._show_link_form({"base": self._error_key(err)})

        # Missing flag (old firmware): assume home automation, as the router does.
        model_info = freebox_config.get("model_info") or {}
        if model_info.get("has_home_automation") is not False:
            return await self.async_step_permissions()
        return self._create_entry()

    def _show_link_form(self, errors: dict[str, str] | None = None) -> ConfigFlowResult:
        """Link form, with the registration name (default: this host name)."""
        return self.async_show_form(
            step_id="link",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_REGISTRATION_NAME,
                        default=self._registration_name or socket.gethostname(),
                    ): str
                }
            ),
            errors=errors or {},
        )

    def _log_error(self, step: str, err: Exception) -> None:
        """Log a failed step: with a traceback only when unexpected."""
        if self._error_key(err) == "unknown":
            _LOGGER.exception("Unexpected error during '%s' with %s", step, self._host)
        else:
            _LOGGER.error("Freebox %s, step '%s': %s", self._host, step, err)

    async def async_step_permissions(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Check the home, camera and settings permissions (home automation boxes)."""
        try:
            fbx = await self._async_connect()
            try:
                permissions = await fbx.get_permissions() or {}
            finally:
                await async_close_api(fbx)
        except Exception as err:  # noqa: BLE001 - mapped to a form error
            self._log_error("permissions", err)
            return self.async_show_form(
                step_id="permissions", errors={"base": self._error_key(err)}
            )

        for permission, error in (
            ("home", "home_permission"),
            (FreeboxHomeCategory.CAMERA.value, "camera_permission"),
            ("settings", "settings_permission"),
        ):
            if not permissions.get(permission):
                _LOGGER.warning(
                    "Freebox %s: '%s' permission not granted", self._host, permission
                )
                return self.async_show_form(
                    step_id="permissions", errors={"base": error}
                )
        return self._create_entry()

    def _create_entry(self) -> ConfigFlowResult:
        """Create the entry, titled after the host."""
        data: dict[str, Any] = {CONF_HOST: self._host, CONF_PORT: self._port}
        if self._registration_name:
            data[CONF_REGISTRATION_NAME] = self._registration_name
        return self.async_create_entry(title=self._host, data=data)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """The box refused the application token (or it is missing)."""
        self._host = entry_data[CONF_HOST]
        self._port = entry_data[CONF_PORT]
        self._registration_name = entry_data.get(CONF_REGISTRATION_NAME)
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Request a new application token: the user accepts it on the box."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                # The old token is refused: drop it so that a new one is requested.
                await async_remove_token(self.hass, self._host)
                await async_close_api(await self._async_connect())
            except Exception as err:  # noqa: BLE001 - mapped to a form error
                self._log_error("reauth", err)
                errors["base"] = self._error_key(err)
            else:
                return self.async_update_reload_and_abort(self._get_reauth_entry())
        return self.async_show_form(
            step_id="reauth_confirm",
            description_placeholders={"host": self._host},
            errors=errors,
        )

    @override
    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Start from a box discovered on the network (``_fbx-api._tcp``)."""
        # The box announces its remote access domain and HTTPS port (random on
        # recent models such as the Ultra), not the address it was found at.
        properties = discovery_info.properties
        host = properties.get("api_domain")
        port = properties.get("https_port")
        if not host or not port:
            return self.async_abort(reason="not_supported")
        try:
            port = int(port)
        except (TypeError, ValueError):
            return self.async_abort(reason="not_supported")
        # Already configured: follow a port change (it may change on reboot).
        await self.async_set_unique_id(host)
        self._abort_if_unique_id_configured(updates={CONF_PORT: port})
        return await self.async_step_user({CONF_HOST: host, CONF_PORT: port})

    def _is_box_of(self, entry: FreeboxConfigEntry, mac: str) -> bool:
        """True when ``mac`` is the box of the entry, or its box is not known yet."""
        boxes = {
            identifier
            for device in dr.async_entries_for_config_entry(
                dr.async_get(self.hass), entry.entry_id
            )
            if device.via_device_id is None
            for domain, identifier in device.identifiers
            if domain == DOMAIN
        }
        return not boxes or mac in boxes

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change host or port, reusing the token (it is bound to the box)."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                host = validate_host(user_input[CONF_HOST])
            except ValueError:
                errors[CONF_HOST] = "invalid_host"
            else:
                if host != entry.data[CONF_HOST] and any(
                    other.unique_id == host
                    for other in self._async_current_entries()
                    if other.entry_id != entry.entry_id
                ):
                    return self.async_abort(reason="already_configured")
                self._host = host
                self._port = int(user_input[CONF_PORT])
                self._registration_name = entry.data.get(CONF_REGISTRATION_NAME)
                old_host = entry.data[CONF_HOST]
                # Two spellings of a host may share one token file
                same_token = token_path(self.hass, host) == token_path(
                    self.hass, old_host
                )
                copied = await async_copy_token(self.hass, old_host, host)
                try:
                    fbx = await self._async_connect()
                    try:
                        # A saved token opens without asking the box anything:
                        # this first request checks the address and the token.
                        config = await fbx.system.get_config()
                    finally:
                        await async_close_api(fbx)
                except Exception as err:  # noqa: BLE001 - mapped to a form error
                    self._log_error("reconfigure", err)
                    refused = isinstance(err, AuthorizationError) and is_token_refused(
                        err
                    )
                    if copied or (refused and not same_token):
                        # Leave no token under an address that does not work; a
                        # retry copies the current one again.
                        await async_remove_token(self.hass, host)
                    errors["base"] = self._error_key(err)
                else:
                    if not self._is_box_of(entry, config["mac"]):
                        return self.async_abort(reason="wrong_freebox")
                    if not same_token:  # else it would outlive the entry
                        await async_remove_token(self.hass, old_host)
                    return self.async_update_reload_and_abort(
                        entry,
                        unique_id=host,
                        title=host,
                        data_updates={CONF_HOST: host, CONF_PORT: self._port},
                    )
        current = user_input or entry.data
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_HOST, default=current[CONF_HOST]): str,
                    probatio.Required(CONF_PORT, default=current[CONF_PORT]): _int_in(
                        PORT_RANGE
                    ),
                }
            ),
            errors=errors,
        )


def _number(bounds: tuple[int, int], unit: str) -> NumberSelector:
    """Box for a whole number within inclusive ``(min, max)`` bounds."""
    return NumberSelector(
        NumberSelectorConfig(
            min=bounds[0],
            max=bounds[1],
            step=1,
            mode=NumberSelectorMode.BOX,
            unit_of_measurement=unit,
        )
    )


def _flatten(user_input: Mapping[str, Any]) -> dict[str, Any]:
    """Options as stored (flat), from the form values grouped by section."""
    options: dict[str, Any] = {}
    for key, value in user_input.items():
        if isinstance(value, Mapping):
            options.update(value)
        else:
            options[key] = value
    return options


# Options entered with a number selector
_INTEGER_OPTIONS = (
    CONF_REBOOT_INTERVAL_DAYS,
    CONF_TEMP_REFRESH_INTERVAL,
    CONF_TEMP_REFRESH_DURATION,
    *POLLING_OPTIONS,
)


def _options_schema(current: FreeboxOptions) -> probatio.Schema:
    """Options form, filled with the current values."""
    polling = {
        probatio.Required(key, default=getattr(current, key)): _number(
            option.bounds, UnitOfTime.SECONDS
        )
        for key, option in POLLING_OPTIONS.items()
    }
    fast_refresh = {
        probatio.Required(
            CONF_TEMP_REFRESH_INTERVAL, default=current.temp_refresh_interval
        ): _number(TEMP_REFRESH_INTERVAL_RANGE, UnitOfTime.SECONDS),
        probatio.Required(
            CONF_TEMP_REFRESH_DURATION, default=current.temp_refresh_duration
        ): _number(TEMP_REFRESH_DURATION_RANGE, UnitOfTime.SECONDS),
    }
    reboot = {
        probatio.Required(CONF_AUTO_REBOOT, default=current.auto_reboot): (
            BooleanSelector()
        ),
        probatio.Required(
            CONF_REBOOT_INTERVAL_DAYS, default=current.reboot_interval_days
        ): _number(REBOOT_INTERVAL_RANGE, UnitOfTime.DAYS),
        probatio.Required(
            CONF_REBOOT_TIME, default=current.reboot_time
        ): TimeSelector(),
    }
    return probatio.Schema(
        {
            probatio.Optional(
                CONF_ALARM_CODE,
                description={"suggested_value": current.alarm_code or ""},
            ): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
            probatio.Required(SECTION_POLLING): section(
                probatio.Schema(polling), {"collapsed": True}
            ),
            probatio.Required(SECTION_FAST_REFRESH): section(
                probatio.Schema(fast_refresh), {"collapsed": True}
            ),
            probatio.Required(SECTION_SCHEDULED_REBOOT): section(
                probatio.Schema(reboot), {"collapsed": True}
            ),
        }
    )


class FreeboxOptionsFlowHandler(OptionsFlowWithReload):
    """Alarm code, polling, fast refresh and reboot options (sections, stored flat)."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and validate the options form."""
        errors: dict[str, str] = {}
        if user_input is not None:
            options = _flatten(user_input)
            try:
                options[CONF_REBOOT_TIME] = validate_reboot_time(
                    options.get(CONF_REBOOT_TIME, "")
                )
            except ValueError:
                errors["base"] = "invalid_time"
            else:
                # The number selectors return floats
                for key in _INTEGER_OPTIONS:
                    options[key] = int(options[key])
                options[CONF_ALARM_CODE] = str(
                    options.get(CONF_ALARM_CODE) or ""
                ).strip()
                return self.async_create_entry(data=options)

        return self.async_show_form(
            step_id="init",
            data_schema=_options_schema(sanitize_options(self.config_entry.options)),
            errors=errors,
        )
