"""Diagnostics: raw Freebox data, for the whole box or one home node.

Credentials, addresses, serials and the alarm code are redacted; LAN host
names are left out entirely.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict
import time
from typing import Any

from homeassistant.components.diagnostics import REDACTED, async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry

from .box.router import FreeboxConfigEntry
from .const import DOMAIN
from .logic.nodes import SECRET_ENDPOINTS
from .logic.utilities import node_device_identifier
from .logic.validation import CONF_ALARM_CODE

TO_REDACT = {
    CONF_HOST,
    CONF_ALARM_CODE,
    # camera credentials and addresses (node props)
    "Login",
    "Pass",
    "Ip",
    "Mac",
    "Stream",  # URL with the login and password
    # radio pairing of the home devices (node props)
    "Challenge",
    "ItemId",
    # router identity
    "serial",
    "IPv4",
    "IPv6",
    "ipv4",
    "ipv6",
    "mac",
    # LAN port status: MAC addresses and names of the hosts behind each port
    "mac_list",
    # optional settings: share and access passwords, Wi-Fi keys
    "password",
    "login_password",
    "logon_password",
    "logon_user",
    "login_name",
    "remote_domain",
    "key",
    "ip",
}


def _redact_nodes(nodes: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Raw nodes without credentials, nor the values of secret endpoints."""
    return [
        async_redact_data(
            {
                **node,
                "show_endpoints": [
                    {**endpoint, "value": REDACTED, "history": REDACTED}
                    if endpoint.get("name") in SECRET_ENDPOINTS
                    else endpoint
                    for endpoint in node.get("show_endpoints") or []
                ],
            },
            TO_REDACT,
        )
        for node in nodes
    ]


def _router_summary(entry: FreeboxConfigEntry) -> dict[str, Any]:
    """State of the router object: capabilities, refresh policy, events."""
    router = entry.runtime_data
    return {
        "model": router.model,
        "model_id": router.model_id,
        "has_home_automation": router.has_home_automation,
        "name": router.name,
        "hw_version": router.hw_version,
        "options": async_redact_data(asdict(router.options), TO_REDACT),
        "available": router.available,
        "subscribed_topics": len(router.signals.topics()),
        "supports_hosts": router.supports_hosts,
        "supports_raid": router.supports_raid,
        "supports_lan_ports": router.supports_lan_ports,
        "home_granted": router.home.granted,
        "hosts_count": len(router.devices),
        "temperature_sensors": router.sensors_temperature,
        "connection_sensors": async_redact_data(router.sensors_connection, TO_REDACT),
        "fans": list(router.fans.values()),
        "wifi_enabled": router.wifi_enabled,
        "present_node_ids": sorted(router.home.present_node_ids),
        "fast_refresh_node_ids": router.home.fast_refresh_node_ids,
        "poll_intervals": router.poll_intervals,
        "box_uptime": router.uptime,
        "io_homecontrol_hung": router.home.io_health.hung(time.monotonic()),
        "features": {
            "watched_groups": sorted(router.features.watched_groups),
            "unsupported": sorted(router.features.unsupported),
            "media": router.features.media,
            "wifi_networks": len(router.features.bss),
            "parental_filters": len(router.features.parental),
            "port_forwards": len(router.features.redirs),
            "players": len(router.features.players),
            "settings": async_redact_data(router.features.settings, TO_REDACT),
        },
        "events": {
            "connected": router.events.connected,
            "accepted": sorted(router.events.accepted),
            "rejected": sorted(router.events.rejected),
            "lan_pushed": router.events.lan_pushed,
            "home_pushed": router.home_pushed,
        },
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: FreeboxConfigEntry
) -> dict[str, Any]:
    """Diagnostics of the whole Freebox."""
    router = entry.runtime_data
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "router": _router_summary(entry),
        "home_nodes": _redact_nodes(router.home.nodes.values()),
        "disks": async_redact_data(list(router.disks.values()), TO_REDACT),
        "raids": async_redact_data(list(router.raids.values()), TO_REDACT),
        "lan_ports": async_redact_data(list(router.lan_ports.values()), TO_REDACT),
        "lan_port_stats": router.lan_port_stats,
    }


async def async_get_device_diagnostics(
    hass: HomeAssistant, entry: FreeboxConfigEntry, device: DeviceEntry
) -> dict[str, Any]:
    """Diagnostics of one device: the raw data of its home node, if any."""
    router = entry.runtime_data
    wanted = {ident for domain, ident in device.identifiers if domain == DOMAIN}
    node_ids = sorted(
        i for i in router.home.nodes if node_device_identifier(router.mac, i) in wanted
    )
    nodes = [router.home.nodes[i] for i in node_ids]
    return {
        "router": _router_summary(entry),
        "device_identifiers": node_ids,
        "home_nodes": _redact_nodes(nodes),
    }
