"""Diagnostics of the config entry and of one device."""

from __future__ import annotations

from custom_components.freebox_home.const import DOMAIN
from custom_components.freebox_home.diagnostics import (
    async_get_config_entry_diagnostics,
    async_get_device_diagnostics,
)
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.components.diagnostics import REDACTED
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import ALARM_ID, CAMERA_ID, MAC


async def test_entry_diagnostics(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Raw data, with addresses and credentials redacted."""
    data = await async_get_config_entry_diagnostics(hass, init_integration)
    assert data["entry"]["data"]["host"] == REDACTED
    router = data["router"]
    assert router["model"] == "Freebox Delta"
    assert router["connection_sensors"]["ipv4"] == REDACTED
    assert router["poll_intervals"]["home"] == 60  # alarm disarmed
    assert router["box_uptime"] >= 3600
    assert router["io_homecontrol_hung"] is False
    assert router["events"]["connected"] is False
    camera = next(node for node in data["home_nodes"] if node["id"] == CAMERA_ID)
    assert set(camera["props"]) == {"Ip", "Login", "Pass", "Stream"}
    assert set(camera["props"].values()) == {REDACTED}
    for secret in ("p%40ss", "9876", "447599f5cab8", "e515a55b"):
        assert secret not in str(data)
    assert data["lan_ports"][0]["mac_list"] == REDACTED
    assert "Téléphone" not in str(data)


async def test_device_diagnostics(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """The raw data of the device's home node."""
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{MAC}-node_{ALARM_ID}"), init_integration.entry_id
    )
    data = await async_get_device_diagnostics(hass, init_integration, device)
    assert data["device_identifiers"] == [ALARM_ID]
    assert data["home_nodes"][0]["label"] == "Alarme"
    assert "9876" not in str(data)  # the alarm code
