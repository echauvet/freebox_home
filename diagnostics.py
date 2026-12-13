"""Diagnostics: raw data the Freebox returns, to debug without guessing.

Download them from the integration page (whole box) or from a device page
(one home node). Credentials, addresses, serial numbers and the alarm code
are redacted; LAN host names are not included at all.
"""

from __future__ import annotations

from dataclasses import asdict
import time
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry

from .const import DOMAIN
from .logic.utilities import node_device_identifier
from .logic.validation import CONF_ALARM_CODE
from .router import FreeboxConfigEntry

TO_REDACT = {
    CONF_HOST,
    CONF_ALARM_CODE,
    # camera credentials and addresses (node props)
    "Login",
    "Pass",
    "Ip",
    "Mac",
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
        "home_granted": router.home_granted,
        "hosts_count": len(router.devices),
        "temperature_sensors": router.sensors_temperature,
        "connection_sensors": async_redact_data(router.sensors_connection, TO_REDACT),
        "fans": list(router.fans.values()),
        "wifi_enabled": router.wifi_enabled,
        "present_node_ids": sorted(router.present_node_ids),
        "fast_refresh_node_ids": router.fast_refresh_node_ids,
        "poll_intervals": router.poll_intervals,
        "box_uptime": router.uptime,
        "io_homecontrol_hung": router.io_health.hung(time.monotonic()),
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
        "home_nodes": async_redact_data(list(router.home_nodes.values()), TO_REDACT),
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
        i for i in router.home_nodes if node_device_identifier(router.mac, i) in wanted
    )
    nodes = [router.home_nodes[i] for i in node_ids]
    return {
        "router": _router_summary(entry),
        "device_identifiers": node_ids,
        "home_nodes": async_redact_data(nodes, TO_REDACT),
    }
