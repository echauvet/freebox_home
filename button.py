"""Buttons: reboot, calls, phone ring, WPS per Wi-Fi network, Wake-on-LAN per host."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import override

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import FreeboxEntity, async_add_new_entities, command_error
from .logic.features import bss_label
from .logic.pubsub import TOPIC_HOST_LIST, TOPIC_SETTINGS
from .router import FREEBOX_ERRORS, FreeboxConfigEntry, FreeboxRouter


@dataclass(frozen=True, kw_only=True)
class FreeboxButtonEntityDescription(ButtonEntityDescription):
    """Button description with the action to run."""

    async_press: Callable[[FreeboxRouter], Awaitable[None]]


# The description *key* is part of the unique_id: never change it.
BUTTON_DESCRIPTIONS: tuple[FreeboxButtonEntityDescription, ...] = (
    FreeboxButtonEntityDescription(
        key="reboot",
        translation_key="reboot",
        device_class=ButtonDeviceClass.RESTART,
        async_press=lambda router: router.reboot(),
    ),
    FreeboxButtonEntityDescription(
        key="mark_calls_as_read",
        translation_key="mark_calls_as_read",
        entity_category=EntityCategory.DIAGNOSTIC,
        async_press=lambda router: router.async_mark_calls_as_read(),
    ),
    # Find the handsets: ring for a few seconds (disabled by default)
    FreeboxButtonEntityDescription(
        key="ring_dect",
        translation_key="ring_dect",
        entity_registry_enabled_default=False,
        async_press=lambda router: router.features.async_ring(dect=True),
    ),
    FreeboxButtonEntityDescription(
        key="ring_fxs",
        translation_key="ring_fxs",
        entity_registry_enabled_default=False,
        async_press=lambda router: router.features.async_ring(dect=False),
    ),
)


# Requests are serialised by the router: no limit needed here.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the router buttons."""
    router = entry.runtime_data
    async_add_entities(
        FreeboxButton(router, description) for description in BUTTON_DESCRIPTIONS
    )
    async_add_new_entities(
        entry,
        async_add_entities,
        TOPIC_SETTINGS,
        lambda: router.features.bss,
        lambda bss_id: [FreeboxWpsButton(router, bss_id)],
    )
    async_add_new_entities(
        entry,
        async_add_entities,
        TOPIC_HOST_LIST,
        lambda: (mac for mac in router.devices if mac != router.mac),
        lambda mac: [FreeboxWakeOnLanButton(router, mac)],
    )


class FreeboxButton(FreeboxEntity, ButtonEntity):
    """Router action button (unavailable while the box does not answer)."""

    entity_description: FreeboxButtonEntityDescription

    def __init__(
        self, router: FreeboxRouter, description: FreeboxButtonEntityDescription
    ) -> None:
        """Initialise the button."""
        super().__init__(router)
        self.entity_description = description
        self._attr_unique_id = f"{router.mac} {description.key}"

    @override
    async def async_press(self) -> None:
        """Run the action.

        Raises:
            HomeAssistantError: the box refused the action or did not answer.
        """
        try:
            await self.entity_description.async_press(self._router)
        except FREEBOX_ERRORS as err:
            raise command_error(err) from err


class FreeboxPressButton(FreeboxEntity, ButtonEntity):
    """Button disabled by default whose press runs ``_async_press``."""

    _attr_entity_registry_enabled_default = False

    async def _async_press(self) -> None:
        raise NotImplementedError

    @override
    async def async_press(self) -> None:
        """Run the action; HomeAssistantError if the box refuses it."""
        try:
            await self._async_press()
        except FREEBOX_ERRORS as err:
            raise command_error(err) from err


class FreeboxWpsButton(FreeboxPressButton):
    """Start a WPS session on one Wi-Fi network (BSS)."""

    _attr_translation_key = "wps"

    def __init__(self, router: FreeboxRouter, bss_id: str) -> None:
        """Name it after the network."""
        super().__init__(router)
        self._bss_id = bss_id
        self._attr_unique_id = f"{router.mac} wps {bss_id}"
        self._attr_translation_placeholders = {
            "name": bss_label(router.features.bss[bss_id], router.features.ap_names)
        }

    @override
    async def _async_press(self) -> None:
        await self._router.features.async_start_wps(self._bss_id)


class FreeboxWakeOnLanButton(FreeboxPressButton):
    """Wake a LAN host (Wake-on-LAN); attached to the host's device."""

    _attr_translation_key = "wake_on_lan"

    def __init__(self, router: FreeboxRouter, mac: str) -> None:
        """Bind to the host MAC address."""
        super().__init__(router)
        self._mac = mac
        self._attr_unique_id = f"{router.mac} wol {mac}"

    @property
    @override
    def device_info(self) -> DeviceInfo:
        """The host's device (created by its tracker)."""
        return DeviceInfo(connections={(CONNECTION_NETWORK_MAC, self._mac)})

    @override
    async def _async_press(self) -> None:
        await self._router.features.async_wake_on_lan(self._mac)
