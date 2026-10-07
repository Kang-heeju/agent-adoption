"""Cut a full-page screenshot into tiles a vision model can read.

Models downscale images whose long edge exceeds about 1568px, which would make the
small text of a 1280x20000 page unreadable; tiles keep it at native resolution.
"""

import io
from dataclasses import dataclass

from PIL import Image, UnidentifiedImageError

MAX_EDGE = 1568
# Decoding allocates width x height x 3 bytes; our screenshots are at most 1280x20000.
MAX_PIXELS = 40_000_000
_JPEG_QUALITY = 80


@dataclass(frozen=True)
class Tiles:
    images: tuple[bytes, ...]  # JPEG, top to bottom
    cut_off: bool  # True: the page continued below the last tile


def tile_screenshot(
    data: bytes, *, tile_height: int, max_tiles: int, max_pixels: int = MAX_PIXELS
) -> Tiles:
    try:
        image = Image.open(io.BytesIO(data))  # reads the header only
        if image.width * image.height > max_pixels:
            raise ValueError(f"스크린샷이 너무 큽니다: {image.width}x{image.height}")
        image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError(f"스크린샷을 읽을 수 없습니다: {exc}") from None
    page = _fit_width(image.convert("RGB"))
    tops = range(0, page.height, tile_height)
    images = tuple(
        _jpeg(page.crop((0, top, page.width, min(top + tile_height, page.height))))
        for top in list(tops)[:max_tiles]
    )
    return Tiles(images=images, cut_off=len(tops) > max_tiles)


def _fit_width(image: Image.Image) -> Image.Image:
    if image.width <= MAX_EDGE:
        return image
    height = round(image.height * MAX_EDGE / image.width)
    return image.resize((MAX_EDGE, height))


def _jpeg(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=_JPEG_QUALITY)
    return buffer.getvalue()
