"""Switches: Wi-Fi, box settings, Wi-Fi networks, parental filters, forwards.

Also one switch per boolean slot of a Freebox Home node.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
import logging
from typing import Any, override

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    SETTING_SWITCHES,
    FreeboxHomeCategory,
    FreeboxSettingSwitchDescription,
)
from .entity import (
    FreeboxEntity,
    FreeboxFeatureEntity,
    FreeboxHomeEntity,
    async_add_new_entities,
    async_add_node_entities,
    command_error,
)
from .logic.features import (
    bss_enabled,
    bss_label,
    parental_allowed,
    parental_label,
    redir_label,
    setting_flag,
)
from .logic.nodes import binary_state, find_endpoint_id
from .logic.pubsub import TOPIC_SETTINGS, TOPIC_WIFI
from .router import FREEBOX_ERRORS, FreeboxConfigEntry, FreeboxRouter

_LOGGER = logging.getLogger(__name__)


# Requests are serialised by the router: no limit needed here.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the Wi-Fi switch and one switch per boolean slot of each home node.

    Shutters are skipped: they are handled by the cover platform.
    """
    router = entry.runtime_data
    features = router.features
    async_add_entities(
        [
            FreeboxWifiSwitch(router),
            *(FreeboxSettingSwitch(router, desc) for desc in SETTING_SWITCHES),
        ]
    )
    async_add_new_entities(
        entry,
        async_add_entities,
        TOPIC_SETTINGS,
        lambda: features.bss,
        lambda bss_id: [FreeboxBssSwitch(router, bss_id)],
    )
    async_add_new_entities(
        entry,
        async_add_entities,
        TOPIC_SETTINGS,
        lambda: features.parental,
        lambda filter_id: [FreeboxParentalSwitch(router, filter_id)],
    )
    async_add_new_entities(
        entry,
        async_add_entities,
        TOPIC_SETTINGS,
        lambda: features.redirs,
        lambda redir_id: [FreeboxRedirSwitch(router, redir_id)],
    )
    async_add_node_entities(entry, async_add_entities, _node_entities)


def _node_entities(
    router: FreeboxRouter, node: Mapping[str, Any]
) -> list[FreeboxHomeNodeSwitch]:
    """One switch per boolean slot of a node (shutters excepted)."""
    if node.get("category") == FreeboxHomeCategory.SHUTTER:
        return []
    return [
        FreeboxHomeNodeSwitch(router, node, endpoint)
        for endpoint in node.get("show_endpoints") or []
        if endpoint.get("ep_type") == "slot" and endpoint.get("value_type") == "bool"
    ]


class FreeboxHomeNodeSwitch(FreeboxHomeEntity, SwitchEntity):
    """Boolean slot of a home node; its state comes from the signal of the same name."""

    def __init__(
        self,
        router: FreeboxRouter,
        node: Mapping[str, Any],
        endpoint: Mapping[str, Any],
    ) -> None:
        """Initialise from the slot endpoint, named after it."""
        super().__init__(router, node)
        name = endpoint["name"]
        self._set_endpoint_id: int = endpoint["id"]
        self._get_endpoint_id = find_endpoint_id(
            node.get("show_endpoints"), "signal", name
        )
        self._attr_unique_id = f"{router.mac} {name} {self._node_id} {endpoint['id']}"
        self._attr_name = name

    @property
    @override
    def is_on(self) -> bool | None:
        """State reported by the node."""
        return binary_state(self.endpoint_value(self._get_endpoint_id))

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on."""
        await self.async_send_command(self._set_endpoint_id, True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        await self.async_send_command(self._set_endpoint_id, False)


class FreeboxWifiSwitch(FreeboxEntity, SwitchEntity):
    """Global Wi-Fi of the router.

    Beware: turning it off also disconnects Home Assistant if it reaches the
    box over Wi-Fi.
    """

    _topics = (TOPIC_WIFI,)
    _attr_translation_key = "wifi"

    def __init__(self, router: FreeboxRouter) -> None:
        """Initialise the switch."""
        super().__init__(router)
        self._attr_unique_id = f"{router.mac} wifi"

    @property
    @override
    def is_on(self) -> bool | None:
        """Wi-Fi state from the last poll."""
        return self._router.wifi_enabled

    async def _async_set_state(self, enabled: bool) -> None:
        """Switch the Wi-Fi, turning Freebox errors into Home Assistant errors."""
        try:
            await self._router.set_wifi_enabled(enabled)
        except FREEBOX_ERRORS as err:
            raise command_error(err) from err

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable Wi-Fi."""
        await self._async_set_state(True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable Wi-Fi."""
        await self._async_set_state(False)


class FreeboxFeatureSwitch(FreeboxFeatureEntity, SwitchEntity):
    """Switch of an optional API group; subclasses define ``_async_set``."""

    _topics = (TOPIC_SETTINGS,)

    async def _async_set(self, on: bool) -> None:
        raise NotImplementedError

    async def _async_run(self, request: Callable[[], Awaitable[None]]) -> None:
        try:
            await request()
        except FREEBOX_ERRORS as err:
            raise command_error(err) from err

    @override
    def _has_data(self) -> bool:
        return self.is_on is not None

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on."""
        await self._async_run(lambda: self._async_set(True))

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        await self._async_run(lambda: self._async_set(False))


class FreeboxSettingSwitch(FreeboxFeatureSwitch):
    """Boolean field of a box setting (share, DMZ, UPnP, 4G, LED strip...)."""

    entity_description: FreeboxSettingSwitchDescription

    def __init__(
        self, router: FreeboxRouter, description: FreeboxSettingSwitchDescription
    ) -> None:
        """Bind to the setting field."""
        super().__init__(router)
        self.entity_description = description
        self._watch_key = description.setting
        self._attr_unique_id = f"{router.mac} {description.key}"

    @property
    @override
    def is_on(self) -> bool | None:
        """Field value, None when unknown or absent on this model."""
        desc = self.entity_description
        return setting_flag(
            self._router.features.settings.get(desc.setting), desc.field
        )

    @override
    async def _async_set(self, on: bool) -> None:
        desc = self.entity_description
        await self._router.features.async_set_setting(desc.setting, {desc.field: on})


class FreeboxBssSwitch(FreeboxFeatureSwitch):
    """One Wi-Fi network (BSS), on one band."""

    _attr_translation_key = "bss"
    _watch_key = "bss"

    def __init__(self, router: FreeboxRouter, bss_id: str) -> None:
        """Name it ``Wi-Fi <SSID> (<band>)``."""
        super().__init__(router)
        self._bss_id = bss_id
        self._attr_unique_id = f"{router.mac} bss {bss_id}"
        self._attr_translation_placeholders = {
            "name": bss_label(router.features.bss[bss_id], router.features.ap_names)
        }

    @property
    @override
    def is_on(self) -> bool | None:
        """Network enabled."""
        return bss_enabled(self._router.features.bss.get(self._bss_id))

    @override
    async def _async_set(self, on: bool) -> None:
        await self._router.features.async_set_bss_enabled(self._bss_id, on)


class FreeboxParentalSwitch(FreeboxFeatureSwitch):
    """Internet access of the devices of a parental filter (off = blocked)."""

    _attr_translation_key = "parental"
    _watch_key = "parental"

    def __init__(self, router: FreeboxRouter, filter_id: int) -> None:
        """Name it after the filter description."""
        super().__init__(router)
        self._filter_id = filter_id
        self._attr_unique_id = f"{router.mac} parental {filter_id}"
        self._attr_translation_placeholders = {
            "name": parental_label(router.features.parental[filter_id])
        }

    @property
    @override
    def is_on(self) -> bool | None:
        """Access allowed right now."""
        return parental_allowed(self._router.features.parental.get(self._filter_id))

    @override
    async def _async_set(self, on: bool) -> None:
        await self._router.features.async_set_parental(self._filter_id, on)


class FreeboxRedirSwitch(FreeboxFeatureSwitch):
    """One port forward of the firewall."""

    _attr_translation_key = "redir"
    _attr_entity_category = EntityCategory.CONFIG
    _watch_key = "redirs"

    def __init__(self, router: FreeboxRouter, redir_id: int) -> None:
        """Name it after the comment, or the protocol and port."""
        super().__init__(router)
        self._redir_id = redir_id
        self._attr_unique_id = f"{router.mac} redir {redir_id}"
        self._attr_translation_placeholders = {
            "name": redir_label(router.features.redirs[redir_id])
        }

    @property
    @override
    def is_on(self) -> bool | None:
        """Forward enabled."""
        enabled = (self._router.features.redirs.get(self._redir_id) or {}).get(
            "enabled"
        )
        return enabled if isinstance(enabled, bool) else None

    @override
    async def _async_set(self, on: bool) -> None:
        await self._router.features.async_set_redir(self._redir_id, on)
