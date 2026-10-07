import json

import pytest

from agent_adoption.checks.html_signals import (
    image_alt_coverage,
    meta_description,
    page_title,
    product_jsonld,
)


def jsonld(data: object, script_type: str = "application/ld+json") -> str:
    return f'<script type="{script_type}">{json.dumps(data, ensure_ascii=False)}</script>'


PRODUCT = {
    "@context": "https://schema.org",
    "@type": "Product",
    "name": "블루투스 스피커",
    "offers": {"@type": "Offer", "price": "24900", "priceCurrency": "KRW"},
}


class TestProductJsonLd:
    def test_finds_name_and_price(self) -> None:
        found = product_jsonld(f"<html><head>{jsonld(PRODUCT)}</head></html>")
        assert found.has_product and found.has_name and found.has_price
        assert found.invalid_blocks == 0

    @pytest.mark.parametrize(
        "data",
        [
            {"@graph": [{"@type": "WebPage"}, PRODUCT]},
            [{"@type": "BreadcrumbList"}, PRODUCT],
            {"@type": "ItemPage", "mainEntity": PRODUCT},
            {**PRODUCT, "@type": ["Product", "Thing"]},
        ],
    )
    def test_finds_products_nested_in_graphs_lists_and_entities(self, data: object) -> None:
        assert product_jsonld(jsonld(data)).has_price

    @pytest.mark.parametrize(
        "offers",
        [
            [{"@type": "Offer", "price": 24900}],
            {"@type": "AggregateOffer", "lowPrice": "19900"},
            {"@type": "Offer", "priceSpecification": {"price": "24900"}},
        ],
    )
    def test_accepts_the_common_price_shapes(self, offers: object) -> None:
        assert product_jsonld(jsonld({**PRODUCT, "offers": offers})).has_price

    def test_product_without_offers_has_no_price(self) -> None:
        found = product_jsonld(jsonld({"@type": "Product", "name": "스피커"}))
        assert found.has_product and not found.has_price

    def test_other_types_and_broken_json_are_not_products(self) -> None:
        html = jsonld({"@type": "Organization", "name": "몰"}) + (
            '<script type="application/ld+json">{"@type": "Product",</script>'
        )
        found = product_jsonld(html)
        assert not found.has_product
        assert found.invalid_blocks == 1

    def test_accepts_a_type_with_parameters_or_odd_case(self) -> None:
        assert product_jsonld(jsonld(PRODUCT, "application/ld+json; charset=UTF-8")).has_price
        assert product_jsonld(jsonld(PRODUCT, " Application/LD+JSON ")).has_price

    def test_ignores_scripts_of_other_types(self) -> None:
        assert not product_jsonld(jsonld(PRODUCT, "application/json")).has_product

    def test_json_too_deep_to_parse_counts_as_an_invalid_block(self) -> None:
        deep = "[" * 100_000 + "]" * 100_000
        found = product_jsonld(f'<script type="application/ld+json">{deep}</script>')
        assert found.invalid_blocks == 1

    def test_a_number_too_long_to_parse_counts_as_an_invalid_block(self) -> None:
        huge = '{"@type": "Product", "offers": {"price": ' + "9" * 5000 + "}}"
        found = product_jsonld(f'<script type="application/ld+json">{huge}</script>')
        assert found.invalid_blocks == 1

    def test_a_price_without_digits_is_not_a_price(self) -> None:
        found = product_jsonld(jsonld({**PRODUCT, "offers": {"price": "품절"}}))
        assert found.has_product
        assert not found.has_price

    def test_name_and_price_must_be_in_the_same_product(self) -> None:
        split = [
            {"@type": "Product", "name": "블루투스 스피커"},
            {"@type": "Product", "offers": {"price": "24900"}},
        ]
        found = product_jsonld(jsonld(split))
        assert found.has_name
        assert found.has_price
        assert not found.complete
        assert product_jsonld(jsonld(PRODUCT)).complete

    def test_does_not_recurse_forever_on_deep_nesting(self) -> None:
        deep: dict[str, object] = {"@type": "Thing"}
        for _ in range(200):
            deep = {"child": deep}
        assert not product_jsonld(jsonld(deep)).has_product


class TestImageAlt:
    def test_counts_images_without_an_alt_attribute(self) -> None:
        html = (
            '<body><img src="a.jpg" alt="스피커 정면"><img src="b.jpg">'
            '<img data-src="c.jpg" alt=""><img src="d.jpg"></body>'
        )
        coverage = image_alt_coverage(html)
        assert coverage.total == 4
        assert coverage.missing == 2
        assert coverage.empty == 1

    def test_tracking_pixels_are_not_counted(self) -> None:
        html = '<img src="t.gif" width="1" height="1"><img src="p.gif" width="0">'
        assert image_alt_coverage(html).total == 0


class TestTitleAndDescription:
    def test_reads_title_and_meta_description(self) -> None:
        html = (
            "<html><head><title> 스피커 | 몰 </title>"
            '<meta name="Description" content=" 휴대용 블루투스 스피커 "></head></html>'
        )
        assert page_title(html) == "스피커 | 몰"
        assert meta_description(html) == "휴대용 블루투스 스피커"

    def test_missing_or_blank_values_are_none(self) -> None:
        html = '<html><head><title> </title><meta name="description" content=""></head></html>'
        assert page_title(html) is None
        assert meta_description(html) is None
        assert page_title("<p>no head</p>") is None
