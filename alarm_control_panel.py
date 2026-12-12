"""Alarm control panel for the Freebox Home alarm."""

from __future__ import annotations

from collections.abc import Mapping
import hmac
from typing import Any, override

from homeassistant.components.alarm_control_panel import (
    AlarmControlPanelEntity,
    AlarmControlPanelEntityFeature,
    AlarmControlPanelState,
    CodeFormat,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, FreeboxHomeCategory
from .entity import FreeboxHomeEntity, async_add_node_entities
from .logic.nodes import alarm_state as freebox_alarm_state, find_endpoint_id
from .router import FreeboxConfigEntry, FreeboxRouter

# Requests are serialised by the router: no limit needed here.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create one alarm panel per Freebox Home alarm node, also for new nodes."""
    async_add_node_entities(entry, async_add_entities, _node_entities)


def _node_entities(
    router: FreeboxRouter, node: Mapping[str, Any]
) -> list[FreeboxAlarm]:
    """Alarm panel of an alarm node."""
    if node.get("category") != FreeboxHomeCategory.ALARM:
        return []
    return [FreeboxAlarm(router, node)]


class FreeboxAlarm(FreeboxHomeEntity, AlarmControlPanelEntity):
    """Freebox Home alarm.

    When an alarm code is set in the integration options, it is required to
    arm and disarm; otherwise the panel works without code, like the Freebox
    app does.

    Commands are followed for the whole fast refresh duration
    (``stop_when_stable=False``): the exit delay can leave the state on
    "arming" longer than the stability timeout.
    """

    def __init__(self, router: FreeboxRouter, node: Mapping[str, Any]) -> None:
        """Resolve the command endpoints of the alarm node."""
        super().__init__(router, node)
        self._attr_unique_id = f"{router.mac}-node_{self._node_id}"
        self._attr_name = None  # the alarm is its device

        endpoints = (node.get("type") or {}).get("endpoints")
        self._command_trigger = find_endpoint_id(endpoints, "slot", "trigger")
        self._command_arm_away = find_endpoint_id(endpoints, "slot", "alarm1")
        self._command_arm_home = find_endpoint_id(endpoints, "slot", "alarm2")
        self._command_disarm = find_endpoint_id(endpoints, "slot", "off")
        self._command_state = find_endpoint_id(endpoints, "signal", "state")

        features = AlarmControlPanelEntityFeature(0)
        if self._command_arm_away is not None:
            features |= AlarmControlPanelEntityFeature.ARM_AWAY
        if self._command_arm_home is not None:
            features |= AlarmControlPanelEntityFeature.ARM_HOME
        if self._command_trigger is not None:
            features |= AlarmControlPanelEntityFeature.TRIGGER
        self._attr_supported_features = features

        self._code = router.options.alarm_code
        self._attr_code_arm_required = self._code is not None
        if self._code is None:
            self._attr_code_format = None
        elif self._code.isdigit():
            self._attr_code_format = CodeFormat.NUMBER
        else:
            self._attr_code_format = CodeFormat.TEXT

    @property
    @override
    def alarm_state(self) -> AlarmControlPanelState | None:
        """Current state, None when unknown."""
        state = freebox_alarm_state(self.endpoint_value(self._command_state))
        return None if state is None else AlarmControlPanelState(state)

    def _check_code(self, code: str | None) -> None:
        """Reject the command if a code is configured and ``code`` differs."""
        if self._code is None:
            return
        if code is None or not hmac.compare_digest(
            str(code).encode(), self._code.encode()
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="invalid_alarm_code"
            )

    @override
    async def async_alarm_disarm(self, code: str | None = None) -> None:
        """Disarm."""
        self._check_code(code)
        await self.async_send_command(self._command_disarm, stop_when_stable=False)

    @override
    async def async_alarm_arm_away(self, code: str | None = None) -> None:
        """Arm in full (away) mode."""
        self._check_code(code)
        await self.async_send_command(self._command_arm_away, stop_when_stable=False)

    @override
    async def async_alarm_arm_home(self, code: str | None = None) -> None:
        """Arm in partial (home) mode."""
        self._check_code(code)
        await self.async_send_command(self._command_arm_home, stop_when_stable=False)

    @override
    async def async_alarm_trigger(self, code: str | None = None) -> None:
        """Sound the siren (panic). No code needed, as on the keypad."""
        await self.async_send_command(self._command_trigger, stop_when_stable=False)
