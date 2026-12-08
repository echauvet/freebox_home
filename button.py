"""Buttons attached to the Freebox router."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import FreeboxEntity
from .router import FreeboxConfigEntry, FreeboxRouter


@dataclass(frozen=True, kw_only=True)
class FreeboxButtonEntityDescription(ButtonEntityDescription):
    """Button description with the action to run."""

    async_press: Callable[[FreeboxRouter], Awaitable]


# The description *name* is part of the unique_id: never rename it.
BUTTON_DESCRIPTIONS: tuple[FreeboxButtonEntityDescription, ...] = (
    FreeboxButtonEntityDescription(
        key="reboot",
        name="Reboot Freebox",
        device_class=ButtonDeviceClass.RESTART,
        async_press=lambda router: router.reboot(),
    ),
)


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
        self._attr_unique_id = f"{router.mac} {description.name}"

    async def async_press(self) -> None:
        """Run the action."""
        await self.entity_description.async_press(self._router)
