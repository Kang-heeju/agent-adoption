import io

import pytest
from PIL import Image

from agent_adoption.measure.tiles import tile_screenshot


def jpeg(width: int, height: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="JPEG")
    return buffer.getvalue()


def sizes(tiles: tuple[bytes, ...]) -> list[tuple[int, int]]:
    return [Image.open(io.BytesIO(tile)).size for tile in tiles]


def test_cuts_a_tall_screenshot_into_tiles_top_to_bottom() -> None:
    tiles = tile_screenshot(jpeg(1280, 3200), tile_height=1500, max_tiles=10)
    assert sizes(tiles.images) == [(1280, 1500), (1280, 1500), (1280, 200)]
    assert not tiles.cut_off


def test_stops_at_max_tiles_and_says_so() -> None:
    tiles = tile_screenshot(jpeg(1280, 6000), tile_height=1500, max_tiles=2)
    assert len(tiles.images) == 2
    assert tiles.cut_off


def test_scales_down_wide_screenshots() -> None:
    tiles = tile_screenshot(jpeg(3136, 1000), tile_height=1500, max_tiles=10)
    assert sizes(tiles.images) == [(1568, 500)]


def test_unreadable_image_raises_value_error() -> None:
    with pytest.raises(ValueError, match="스크린샷"):
        tile_screenshot(b"not an image", tile_height=1500, max_tiles=10)


def test_refuses_images_too_large_to_decode_safely() -> None:
    with pytest.raises(ValueError, match="너무 큽니다"):
        tile_screenshot(jpeg(100, 200), tile_height=1500, max_tiles=10, max_pixels=10_000)
