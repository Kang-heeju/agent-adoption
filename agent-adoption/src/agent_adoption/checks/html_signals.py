"""Machine-readable signals in a page's HTML: JSON-LD, image alt, title, description."""

import json
from collections.abc import Iterator
from dataclasses import dataclass

from bs4 import BeautifulSoup, Tag

_JSONLD_TYPE = "application/ld+json"
_PRODUCT_TYPES = frozenset({"Product", "ProductGroup", "IndividualProduct", "ProductModel"})
_MAX_JSONLD_DEPTH = 20
_PIXEL_SIZES = frozenset({"0", "1"})


@dataclass(frozen=True)
class ProductJsonLd:
    has_product: bool
    has_name: bool
    has_price: bool
    invalid_blocks: int  # JSON-LD scripts that are not valid JSON


@dataclass(frozen=True)
class ImageAltCoverage:
    total: int
    missing: int  # no alt attribute at all
    empty: int  # alt="" (fine for decorations, loses product images)


def product_jsonld(html: str) -> ProductJsonLd:
    products: list[dict[str, object]] = []
    invalid = 0
    for script in _soup(html).find_all("script"):
        if str(script.get("type", "")).strip().lower() != _JSONLD_TYPE:
            continue
        try:
            data = json.loads(script.get_text())
        except json.JSONDecodeError:
            invalid += 1
            continue
        products.extend(_find_products(data, depth=0))
    return ProductJsonLd(
        has_product=bool(products),
        has_name=any(_present(product.get("name")) for product in products),
        has_price=any(_has_price(product.get("offers")) for product in products),
        invalid_blocks=invalid,
    )


def image_alt_coverage(html: str) -> ImageAltCoverage:
    images = [image for image in _soup(html).find_all("img") if not _is_pixel(image)]
    return ImageAltCoverage(
        total=len(images),
        missing=sum(image.get("alt") is None for image in images),
        empty=sum(str(image.get("alt", "x")).strip() == "" for image in images),
    )


def page_title(html: str) -> str | None:
    title = _soup(html).title
    return _clean(title.get_text()) if title else None


def meta_description(html: str) -> str | None:
    for meta in _soup(html).find_all("meta"):
        if str(meta.get("name", "")).strip().lower() == "description":
            return _clean(str(meta.get("content", "")))
    return None


def _find_products(data: object, *, depth: int) -> Iterator[dict[str, object]]:
    if depth > _MAX_JSONLD_DEPTH:
        return
    if isinstance(data, list):
        for item in data:
            yield from _find_products(item, depth=depth + 1)
    elif isinstance(data, dict):
        if _PRODUCT_TYPES & _types(data.get("@type")):
            yield data
        for value in data.values():
            yield from _find_products(value, depth=depth + 1)


def _types(value: object) -> set[str]:
    if isinstance(value, str):
        return {value.removeprefix("https://schema.org/").removeprefix("http://schema.org/")}
    if isinstance(value, list):
        return {item for entry in value for item in _types(entry)}
    return set()


def _has_price(offers: object) -> bool:
    if isinstance(offers, list):
        return any(_has_price(offer) for offer in offers)
    if not isinstance(offers, dict):
        return False
    if _present(offers.get("price")) or _present(offers.get("lowPrice")):
        return True
    spec = offers.get("priceSpecification")
    return isinstance(spec, dict) and _present(spec.get("price"))


def _present(value: object) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int | float):
        return True
    return isinstance(value, str) and bool(value.strip())


def _is_pixel(image: Tag) -> bool:
    sizes = {str(image.get("width", "")).strip(), str(image.get("height", "")).strip()}
    return bool(sizes & _PIXEL_SIZES)


def _clean(text: str) -> str | None:
    cleaned = " ".join(text.split())
    return cleaned or None


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")
