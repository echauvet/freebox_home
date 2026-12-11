"""Buttons attached to the Freebox router."""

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
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import FreeboxEntity, command_error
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
