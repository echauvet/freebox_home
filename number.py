"""Numbers: brightness of the box screen and LED strip (disabled by default)."""

from __future__ import annotations

from typing import override

from homeassistant.components.number import NumberEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .box.connect import FREEBOX_ERRORS
from .box.router import FreeboxConfigEntry, FreeboxRouter
from .const import SETTING_NUMBERS, FreeboxSettingNumberDescription
from .entity import FreeboxFeatureEntity, command_error
from .logic.pubsub import TOPIC_SETTINGS

# Requests are serialised by the router: no limit needed here.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the setting numbers."""
    router = entry.runtime_data
    async_add_entities(FreeboxSettingNumber(router, desc) for desc in SETTING_NUMBERS)


class FreeboxSettingNumber(FreeboxFeatureEntity, NumberEntity):
    """Numeric field of a box setting."""

    _topics = (TOPIC_SETTINGS,)
    entity_description: FreeboxSettingNumberDescription

    def __init__(
        self, router: FreeboxRouter, description: FreeboxSettingNumberDescription
    ) -> None:
        """Bind to the setting field."""
        super().__init__(router)
        self.entity_description = description
        self._watch_key = description.setting
        self._attr_unique_id = f"{router.mac} {description.key}"

    @override
    def _has_data(self) -> bool:
        return self.native_value is not None

    @property
    @override
    def native_value(self) -> float | None:
        """Field value, None when unknown or absent on this model."""
        desc = self.entity_description
        value = (self._router.features.settings.get(desc.setting) or {}).get(desc.field)
        return (
            float(value)
            if isinstance(value, int | float) and not isinstance(value, bool)
            else None
        )

    @override
    async def async_set_native_value(self, value: float) -> None:
        """Send the new value."""
        desc = self.entity_description
        try:
            await self._router.features.async_set_setting(
                desc.setting, {desc.field: round(value)}
            )
        except FREEBOX_ERRORS as err:
            raise command_error(err) from err
