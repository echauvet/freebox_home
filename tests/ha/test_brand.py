"""Brand images (quality scale rule ``brands``), served by Home Assistant."""

from __future__ import annotations

from pathlib import Path

from custom_components.freebox_home.const import DOMAIN
import pytest
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

BRAND = Path(__file__).parents[2] / "brand"


@pytest.mark.parametrize("image", ["icon.png", "logo.png"])
async def test_brand_images_served(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, image: str
) -> None:
    """The brands view serves the integration's own images, not the CDN's."""
    assert await async_setup_component(hass, "brands", {})
    client = await hass_client()
    response = await client.get(f"/api/brands/integration/{DOMAIN}/{image}")
    assert response.status == 200
    assert await response.read() == (BRAND / image).read_bytes()


def test_brand_image_sizes() -> None:
    """Icon 256x256; logo at most 256 px on its shorter side (brands rules)."""

    def size(name: str) -> tuple[int, int]:
        header = (BRAND / name).read_bytes()[:24]
        assert header[:8] == b"\x89PNG\r\n\x1a\n"
        return int.from_bytes(header[16:20]), int.from_bytes(header[20:24])

    assert size("icon.png") == (256, 256)
    assert 128 <= min(size("logo.png")) <= 256
