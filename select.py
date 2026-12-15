"""Select: download speed mode (disabled by default)."""

from __future__ import annotations

from typing import override

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .box.connect import FREEBOX_ERRORS
from .box.router import FreeboxConfigEntry, FreeboxRouter
from .const import DOWNLOAD_THROTTLING_OPTIONS
from .entity import FreeboxFeatureEntity, command_error
from .logic.features import DOWNLOADS_KEY
from .logic.pubsub import TOPIC_DOWNLOADS

# Requests are serialised by the router: no limit needed here.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the download mode select."""
    async_add_entities([FreeboxThrottlingSelect(entry.runtime_data)])


class FreeboxThrottlingSelect(FreeboxFeatureEntity, SelectEntity):
    """Download manager speed mode: normal, slow, hibernate or schedule."""

    _topics = (TOPIC_DOWNLOADS,)
    _watch_key = DOWNLOADS_KEY
    _attr_translation_key = "download_mode"
    _attr_options = DOWNLOAD_THROTTLING_OPTIONS
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, router: FreeboxRouter) -> None:
        """Initialise."""
        super().__init__(router)
        self._attr_unique_id = f"{router.mac} download_mode"

    @override
    def _has_data(self) -> bool:
        return self._router.features.downloads is not None

    @property
    @override
    def current_option(self) -> str | None:
        """Current mode, None when undocumented."""
        mode = (self._router.features.downloads or {}).get("throttling_mode")
        return mode if mode in DOWNLOAD_THROTTLING_OPTIONS else None

    @override
    async def async_select_option(self, option: str) -> None:
        """Change the mode."""
        try:
            await self._router.features.async_set_throttling(option)
        except FREEBOX_ERRORS as err:
            raise command_error(err) from err
