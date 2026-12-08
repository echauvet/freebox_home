"""Data returned by the mocked Freebox (shapes taken from a Freebox Delta)."""

from __future__ import annotations

from typing import Any

HOST = "abcd1234.fbxos.fr"
PORT = 443
MAC = "68:A3:78:00:00:01"
HOST_MAC = "11:22:33:44:55:66"

SYSTEM_CONFIG: dict[str, Any] = {
    "mac": MAC,
    "model_info": {
        "pretty_name": "Freebox Delta",
        "name": "fbxgw7-r1/full",
        "has_home_automation": True,
    },
    "board_name": "fbxgw7r",
    "firmware_version": "4.9.0",
    "serial": "123456789",
    "uptime_val": 3600,
    "sensors": [
        {"id": "temp_cpum", "name": "Température CPU M", "value": 52},
        {"id": "temp_hdd", "name": "Disque dur", "value": 38},
    ],
    "fans": [{"id": "fan0_speed", "name": "Ventilateur 1", "value": 1800}],
}

CONNECTION_STATUS: dict[str, Any] = {
    "state": "up",
    "rate_down": 123456,
    "rate_up": 6543,
    "bandwidth_down": 8000000000,
    "bandwidth_up": 700000000,
    "ipv4": "82.64.0.1",
    "ipv6": "2a01:e0a::1",
    "media": "ftth",
}

HOSTS: list[dict[str, Any]] = [
    {
        "l2ident": {"id": HOST_MAC, "type": "mac_address"},
        "primary_name": "Téléphone",
        "host_type": "smartphone",
        "active": True,
        "last_time_reachable": 1700000000,
        "last_activity": 1700000100,
    },
    {
        "l2ident": {"id": "AA:00:00:00:00:02", "type": "mac_address"},
        "primary_name": "",
        "host_type": "unknown_type",
        "active": False,
    },
]

CALLS: list[dict[str, Any]] = [
    {"id": 1, "type": "missed", "new": True, "datetime": 1700000000, "name": "Alice"},
    {"id": 2, "type": "missed", "new": False, "datetime": 1700000500, "name": "Bob"},
    {"id": 3, "type": "accepted", "new": True, "datetime": 1700001000, "name": "Eve"},
]

DISKS: list[dict[str, Any]] = [
    {
        "id": 1000,
        "model": "ST1000",
        "firmware": "SC01",
        "partitions": [
            {"id": 2, "label": "Freebox", "total_bytes": 1000, "free_bytes": 250}
        ],
    }
]

RAIDS: list[dict[str, Any]] = [{"id": 0, "name": "md0", "degraded": False}]

LAN_PORTS: list[dict[str, Any]] = [
    {"id": 1, "link": "up", "speed": "1000", "mac_list": [{"mac": HOST_MAC}]},
    {"id": 2, "link": "down", "speed": "10", "name": "Salon"},
]
LAN_PORT_STATS: dict[str, Any] = {"rx_bytes_rate": 1500, "tx_bytes_rate": 300}

WIFI_CONFIG: dict[str, Any] = {"enabled": True}

PERMISSIONS: dict[str, bool] = {"home": True, "camera": True, "settings": True}


def endpoint(
    endpoint_id: int,
    name: str,
    ep_type: str,
    value: Any = None,
    value_type: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """One endpoint of a home node."""
    data: dict[str, Any] = {"id": endpoint_id, "name": name, "ep_type": ep_type}
    if value is not None:
        data["value"] = value
    if value_type is not None:
        data["value_type"] = value_type
    return data | extra


def node(
    node_id: int,
    label: str,
    category: str,
    endpoints: list[dict[str, Any]],
    inherit: str = "node::domus",
    **props: Any,
) -> dict[str, Any]:
    """A home node; ``type.endpoints`` repeats the endpoints, without values."""
    return {
        "id": node_id,
        "label": label,
        "category": category,
        "type": {
            "inherit": inherit,
            "endpoints": [
                {k: v for k, v in ep.items() if k != "value"} for ep in endpoints
            ],
        },
        "show_endpoints": endpoints,
        "props": props,
    }


ALARM_ID = 3
PIR_ID = 4
DWS_ID = 5
KFB_ID = 6
SHUTTER_ID = 7
OPENER_ID = 8
BASIC_SHUTTER_ID = 9
CAMERA_ID = 10
PLUG_ID = 11

HOME_NODES: list[dict[str, Any]] = [
    node(
        ALARM_ID,
        "Alarme",
        "alarm",
        [
            endpoint(1, "trigger", "slot"),
            endpoint(2, "alarm1", "slot"),
            endpoint(3, "alarm2", "slot"),
            endpoint(4, "off", "slot"),
            endpoint(5, "state", "signal", "idle"),
        ],
        FwVersion=11,
    ),
    node(
        PIR_ID,
        "Détecteur",
        "pir",
        [
            endpoint(1, "trigger", "signal", True),
            endpoint(2, "cover", "signal", False),
            endpoint(3, "battery", "signal", 90),
        ],
    ),
    node(
        DWS_ID,
        "Porte",
        "dws",
        [endpoint(1, "trigger", "signal", False), endpoint(2, "battery", "signal", 70)],
    ),
    node(
        KFB_ID,
        "Télécommande",
        "kfb",
        [endpoint(1, "pushed", "signal", 1, history=[{"value": 2}])],
    ),
    node(
        SHUTTER_ID,
        "Cuisine",
        "shutter",
        [
            endpoint(1, "position_set", "signal", 30),
            endpoint(2, "position_set", "slot", 30),
            endpoint(3, "stop", "slot", value_type="bool"),
        ],
        inherit="node::ios",
    ),
    node(
        OPENER_ID,
        "Fenêtre",
        "opener",
        [endpoint(1, "position_set", "signal", 100)],
        inherit="node::ios",
    ),
    node(
        BASIC_SHUTTER_ID,
        "Garage",
        "basic_shutter",
        [
            endpoint(1, "state", "signal", True),
            endpoint(2, "up", "slot"),
            endpoint(3, "down", "slot"),
            endpoint(4, "stop", "slot"),
        ],
        inherit="node::rts",
    ),
    node(
        CAMERA_ID,
        "Caméra",
        "camera",
        [],
        Ip="192.168.1.20",
        Login="freebox",
        Pass="p@ss word",
    ),
    node(
        PLUG_ID,
        "Prise",
        "plug",
        [
            endpoint(1, "power", "slot", value_type="bool"),
            endpoint(2, "power", "signal", True, value_type="bool"),
        ],
    ),
]
