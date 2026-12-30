"""The Freebox OS API calls used by the integration, grouped as on the box.

Each method is one request; it returns the ``result`` of the answer. Paths
follow the Freebox OS API documentation, served in full by the box itself
(``https://mafreebox.freebox.fr/doc/index.html``; the public site lacks groups).

Paths are relative to the version the client uses (v6). A call added to the API
later gives its own version in an absolute path (``/api/v8/...``).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .access import Access

type Payload = Mapping[str, Any]

# Version of the player API (``player/<id>/api/<version>/``)
PLAYER_API_VERSION = "v6"


class Group:
    """API calls sharing one ``Access``."""

    def __init__(self, access: Access) -> None:
        """Calls sent through ``access`` (logged in on first use)."""
        self._access = access


class System(Group):
    """``system/``: model, firmware, sensors; reboot."""

    async def get_config(self) -> Any:
        """GET ``system/``."""
        return await self._access.get("system/")

    async def reboot(self) -> Any:
        """POST ``system/reboot``."""
        return await self._access.post("system/reboot")


class Connection(Group):
    """``connection/``: Internet link state and line details."""

    async def get_status(self) -> Any:
        """GET ``connection/``."""
        return await self._access.get("connection/")

    async def get_xdsl(self) -> Any:
        """GET ``connection/xdsl/``."""
        return await self._access.get("connection/xdsl/")

    async def get_ftth(self) -> Any:
        """GET ``connection/ftth/``."""
        return await self._access.get("connection/ftth/")

    async def get_aggregation(self) -> Any:
        """GET ``connection/aggregation`` (xDSL and 4G, API v10)."""
        return await self._access.get("/api/v10/connection/aggregation")

    async def set_aggregation(self, config: Payload) -> Any:
        """PUT ``connection/aggregation``."""
        return await self._access.put("/api/v10/connection/aggregation", config)


class Lan(Group):
    """``lan/``: devices on the network, Wake on LAN."""

    async def get_hosts_list(self, interface: str = "pub") -> Any:
        """GET ``lan/browser/{interface}``."""
        return await self._access.get(f"lan/browser/{interface}")

    async def wake_lan_host(self, wol: Payload, interface: str = "pub") -> Any:
        """POST ``lan/wol/{interface}/``."""
        return await self._access.post(f"lan/wol/{interface}/", wol)


class Call(Group):
    """``call/log/``: call log."""

    async def get_calls_log(self) -> Any:
        """GET ``call/log/``."""
        return await self._access.get("call/log/")

    async def mark_calls_log_as_read(self) -> Any:
        """POST ``call/log/mark_all_as_read/``."""
        return await self._access.post("call/log/mark_all_as_read/")


class Phone(Group):
    """``phone/``: DECT paging, landline ringing."""

    async def start_dect_page(self) -> Any:
        """POST ``phone/dect_page_start/``."""
        return await self._access.post("phone/dect_page_start/")

    async def stop_dect_page(self) -> Any:
        """POST ``phone/dect_page_stop/``."""
        return await self._access.post("phone/dect_page_stop/")

    async def start_fxs_ring(self) -> Any:
        """POST ``phone/fxs_ring_start/``."""
        return await self._access.post("phone/fxs_ring_start/")

    async def stop_fxs_ring(self) -> Any:
        """POST ``phone/fxs_ring_stop/``."""
        return await self._access.post("phone/fxs_ring_stop/")


class Storage(Group):
    """``storage/``: disks and RAID arrays."""

    async def get_disks(self) -> Any:
        """GET ``storage/disk/``."""
        return await self._access.get("storage/disk/")

    async def get_raids(self) -> Any:
        """GET ``storage/raid/``."""
        return await self._access.get("storage/raid/")


class Switch(Group):
    """``switch/``: Ethernet ports."""

    async def get_status(self) -> Any:
        """GET ``switch/status/``."""
        return await self._access.get("switch/status/")

    async def get_port_stats(self, port_id: int) -> Any:
        """GET ``switch/port/{port_id}/stats``."""
        return await self._access.get(f"switch/port/{port_id}/stats")


class Wifi(Group):
    """``wifi/``: global state, networks (BSS), access points, planning, WPS."""

    async def get_global_config(self) -> Any:
        """GET ``wifi/config/``."""
        return await self._access.get("wifi/config/")

    async def set_global_config(self, config: Payload) -> Any:
        """PUT ``wifi/config/``."""
        return await self._access.put("wifi/config/", config)

    async def get_bss(self) -> Any:
        """GET ``wifi/bss/``."""
        return await self._access.get("wifi/bss/")

    async def edit_wifi_bss(self, bss_id: str, config: Payload) -> Any:
        """PUT ``wifi/bss/{bss_id}``: changes go in ``config``."""
        return await self._access.put(f"wifi/bss/{bss_id}", config)

    async def get_ap_list(self) -> Any:
        """GET ``wifi/ap/``."""
        return await self._access.get("wifi/ap/")

    async def get_wifi_planning(self) -> Any:
        """GET ``wifi/planning/``."""
        return await self._access.get("wifi/planning/")

    async def set_wifi_planning(self, planning: Payload) -> Any:
        """PUT ``wifi/planning/``."""
        return await self._access.put("wifi/planning/", planning)

    async def start_wps_session(self, session: Payload) -> Any:
        """POST ``wifi/wps/start/``."""
        return await self._access.post("wifi/wps/start/", session)


class Home(Group):
    """``home/``: home automation nodes and their endpoints."""

    async def get_home_nodes(self) -> Any:
        """GET ``home/nodes``."""
        return await self._access.get("home/nodes")

    async def get_home_node(self, node_id: int) -> Any:
        """GET ``home/nodes/{node_id}``."""
        return await self._access.get(f"home/nodes/{node_id}")

    async def get_home_endpoint_value(self, node_id: int, endpoint_id: int) -> Any:
        """GET ``home/endpoints/{node_id}/{endpoint_id}``: one value."""
        return await self._access.get(f"home/endpoints/{node_id}/{endpoint_id}")

    async def set_home_endpoint_value(
        self, node_id: int, endpoint_id: int, value: Payload
    ) -> Any:
        """PUT ``home/endpoints/{node_id}/{endpoint_id}``."""
        return await self._access.put(f"home/endpoints/{node_id}/{endpoint_id}", value)


class Player(Group):
    """``player/``: Freebox players (state, volume, media control)."""

    def _path(self, player_id: int, path: str) -> str:
        return f"player/{player_id}/api/{PLAYER_API_VERSION}/{path}"

    async def get_players(self) -> Any:
        """GET ``player``."""
        return await self._access.get("player")

    async def get_player_status(self, player_id: int) -> Any:
        """GET ``player/<id>/.../status/``."""
        return await self._access.get(self._path(player_id, "status/"))

    async def get_player_volume(self, player_id: int) -> Any:
        """GET ``player/<id>/.../control/volume``."""
        return await self._access.get(self._path(player_id, "control/volume"))

    async def update_player_volume(
        self,
        *,
        player_id: int,
        volume: int | None = None,
        mute: bool | None = None,
    ) -> Any:
        """Change the volume and/or the mute state (``None``: unchanged)."""
        data: dict[str, Any] = {}
        if volume is not None:
            data["volume"] = volume
        if mute is not None:
            data["mute"] = mute
        return await self._access.put(self._path(player_id, "control/volume"), data)

    async def execute_media_control_command(self, command: str, player_id: int) -> Any:
        """``play_pause``, ``stop``, ``prev``, ``next``, ``select_...``."""
        return await self._access.post(
            self._path(player_id, "control/mediactrl"), {"cmd": command}
        )

    async def open_media_url(self, url: str, player_id: int) -> Any:
        """POST ``player/<id>/.../control/open``."""
        return await self._access.post(
            self._path(player_id, "control/open"), {"url": url}
        )


class Parental(Group):
    """Parental control: user profiles and their Internet access (API v8)."""

    async def get_profiles(self) -> Any:
        """GET ``profile``: names of the profiles."""
        return await self._access.get("/api/v8/profile")

    async def get_network_controls(self) -> Any:
        """GET ``network_control``: Internet access of every profile."""
        return await self._access.get("/api/v8/network_control")

    async def edit_network_control(self, profile_id: int, config: Payload) -> Any:
        """PUT ``network_control/{profile_id}``."""
        return await self._access.put(f"/api/v8/network_control/{profile_id}", config)


class Fw(Group):
    """``fw/``: port forwarding and DMZ."""

    async def get_all_port_forwarding_configuration(self) -> Any:
        """GET ``fw/redir/``."""
        return await self._access.get("fw/redir/")

    async def edit_port_forwarding_configuration(
        self, redir_id: int, config: Payload
    ) -> Any:
        """PUT ``fw/redir/{redir_id}``."""
        return await self._access.put(f"fw/redir/{redir_id}", config)

    async def get_dmz_configuration(self) -> Any:
        """GET ``fw/dmz/``."""
        return await self._access.get("fw/dmz/")

    async def set_dmz_configuration(self, config: Payload) -> Any:
        """PUT ``fw/dmz/``."""
        return await self._access.put("fw/dmz/", config)


class Download(Group):
    """``downloads/``: download manager."""

    async def get_download_stats(self) -> Any:
        """GET ``downloads/stats/``."""
        return await self._access.get("downloads/stats/")

    async def set_download_throttling(self, mode: str) -> Any:
        """Speed mode: ``normal``, ``slow``, ``hibernate`` or ``schedule``."""
        return await self._access.put("downloads/throttling", {"throttling": mode})

    async def add_download_task_from_url(self, url: str) -> Any:
        """POST ``downloads/add``: the one call that takes a form, not JSON."""
        return await self._access.post_form("downloads/add", {"download_url": url})


class _Settings(Group):
    """A service with one configuration object (``<path>``)."""

    PATH = ""

    async def get_configuration(self) -> Any:
        """GET the configuration."""
        return await self._access.get(self.PATH)

    async def set_configuration(self, config: Payload) -> Any:
        """PUT the configuration."""
        return await self._access.put(self.PATH, config)


class Upnpigd(_Settings):
    """``upnpigd/config/``: UPnP IGD (automatic port opening)."""

    PATH = "upnpigd/config/"


class Upnpav(_Settings):
    """``upnpav/config/``: UPnP AV media server."""

    PATH = "upnpav/config/"


class Airmedia(_Settings):
    """``airmedia/config/``: AirMedia (AirPlay) receiver."""

    PATH = "airmedia/config/"


class Lcd(_Settings):
    """``lcd/config``: front panel display."""

    PATH = "lcd/config"


class Ftp(_Settings):
    """``ftp/config/``: FTP server."""

    PATH = "ftp/config/"


class Netshare(Group):
    """``netshare/``: Windows (Samba) and Mac (AFP) file sharing."""

    async def get_samba_configuration(self) -> Any:
        """GET ``netshare/samba/``."""
        return await self._access.get("netshare/samba/")

    async def set_samba_configuration(self, config: Payload) -> Any:
        """PUT ``netshare/samba/``."""
        return await self._access.put("netshare/samba/", config)

    async def get_afp_configuration(self) -> Any:
        """GET ``netshare/afp/``."""
        return await self._access.get("netshare/afp/")

    async def set_afp_configuration(self, config: Payload) -> Any:
        """PUT ``netshare/afp/``."""
        return await self._access.put("netshare/afp/", config)
