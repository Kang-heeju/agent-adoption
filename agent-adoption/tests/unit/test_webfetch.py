from pathlib import Path

import pytest

from agent_adoption.config import WebFetchConfig
from agent_adoption.models import ExtractionMode
from agent_adoption.webfetch import html_to_markdown

FIXTURES = Path(__file__).parents[1] / "fixtures"
FULL = WebFetchConfig(mode=ExtractionMode.FULL)
MAIN = WebFetchConfig(mode=ExtractionMode.MAIN_CONTENT)


def load(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class TestFullMode:
    def test_keeps_visible_text_headings_and_tables(self) -> None:
        page = html_to_markdown(load("product_static.html"), FULL)
        assert page.used_mode is ExtractionMode.FULL
        assert "# 사운드웨이브 블루투스 스피커 SW-300" in page.markdown
        assert "89,000원" in page.markdown
        assert "블루투스 버전" in page.markdown
        assert "5.3" in page.markdown

    def test_drops_script_and_style_contents(self) -> None:
        page = html_to_markdown(load("product_static.html"), FULL)
        assert "analyticsQueue" not in page.markdown
        assert "font-family" not in page.markdown

    def test_json_ld_inside_script_is_not_visible_to_the_agent(self) -> None:
        """Key premise of the static check: data only in <script> is lost in conversion."""
        page = html_to_markdown(load("product_static.html"), FULL)
        assert "priceCurrency" not in page.markdown

    def test_image_only_information_survives_only_as_alt_text(self) -> None:
        page = html_to_markdown(load("product_static.html"), FULL)
        assert "상세 스펙 안내 이미지" in page.markdown

    def test_text_added_by_javascript_is_missing(self) -> None:
        page = html_to_markdown(load("product_js_price.html"), FULL)
        assert "129,000원" not in page.markdown
        assert "가격 정보를 불러오는 중" in page.markdown


def test_full_conversion_is_the_default() -> None:
    """Week 2 decision: main-content extraction dropped 6 of 20 recoverable facts on the
    dev samples (prices and spec tables sit outside the "article"); full kept all 20."""
    assert WebFetchConfig().mode is ExtractionMode.FULL


class TestMainContentMode:
    def test_extracts_product_text_and_spec_table(self) -> None:
        page = html_to_markdown(load("product_static.html"), MAIN)
        assert page.used_mode is ExtractionMode.MAIN_CONTENT
        assert "89,000원" in page.markdown
        assert "IPX7" in page.markdown
        assert "analyticsQueue" not in page.markdown

    def test_falls_back_to_full_mode_when_main_content_is_too_short(self) -> None:
        config = WebFetchConfig(mode=ExtractionMode.MAIN_CONTENT, min_main_chars=50)
        page = html_to_markdown(load("spa_shell.html"), config)
        assert page.used_mode is ExtractionMode.FULL
        assert "39,000원" not in page.markdown  # client-side rendered: invisible to fetch


class TestLengthLimit:
    def test_truncates_to_max_chars_and_records_original_length(self) -> None:
        config = WebFetchConfig(mode=ExtractionMode.FULL, max_chars=100)
        page = html_to_markdown(load("product_static.html"), config)
        assert page.truncated is True
        assert len(page.markdown) == 100
        assert page.original_chars > 100

    def test_does_not_truncate_short_pages(self) -> None:
        page = html_to_markdown(load("product_static.html"), WebFetchConfig(max_chars=100_000))
        assert page.truncated is False
        assert page.original_chars == len(page.markdown)


class TestEdgeCases:
    @pytest.mark.parametrize("html", ["", "   ", "<html></html>"])
    def test_empty_documents_give_empty_markdown(self, html: str) -> None:
        page = html_to_markdown(html, WebFetchConfig())
        assert page.markdown == ""
        assert page.truncated is False

    def test_collapses_runs_of_blank_lines(self) -> None:
        html = "<p>첫 줄</p>" + "<br>" * 10 + "<p>둘째 줄</p>"
        page = html_to_markdown(html, FULL)
        assert "\n\n\n" not in page.markdown


class TestConfigValidation:
    @pytest.mark.parametrize("max_chars", [0, -1])
    def test_rejects_non_positive_max_chars(self, max_chars: int) -> None:
        with pytest.raises(ValueError):
            WebFetchConfig(max_chars=max_chars)

    def test_rejects_negative_min_main_chars(self) -> None:
        with pytest.raises(ValueError):
            WebFetchConfig(min_main_chars=-1)


class TestNoscript:
    """Without JavaScript, <noscript> content is what the reader actually gets."""

    HTML = (
        "<html><body><h1>상품</h1>"
        "<noscript><p>판매가 100,000원 (자바스크립트 없이 보는 가격)</p></noscript>"
        "</body></html>"
    )

    @pytest.mark.parametrize("mode", list(ExtractionMode))
    def test_noscript_text_is_kept_in_both_modes(self, mode: ExtractionMode) -> None:
        page = html_to_markdown(self.HTML, WebFetchConfig(mode=mode, min_main_chars=0))
        assert "판매가 100,000원" in page.markdown


class TestInlineData:
    """Inline data: URIs carry no words, only budget-eating noise (cf. Firecrawl's
    removeBase64Images default)."""

    SVG = "data:image/svg+xml,%3csvg%20width='24'%3e%3cpath%20d='M1%202'/%3e%3c/svg%3e"

    @pytest.mark.parametrize("mode", list(ExtractionMode))
    def test_data_uri_images_keep_their_alt_but_lose_the_data(self, mode: ExtractionMode) -> None:
        body = "<p>" + "매일두유 상품 설명입니다. " * 30 + "</p>"
        image = f'<img src="{self.SVG}" alt="두유 사진">'
        html = f"<html><body><article>{body}{image}</article></body></html>"
        page = html_to_markdown(html, WebFetchConfig(mode=mode, min_main_chars=50))
        assert "data:image" not in page.markdown
        assert "%3csvg" not in page.markdown

    def test_regular_image_urls_are_kept(self) -> None:
        page = html_to_markdown('<img src="https://cdn.example.com/a.jpg" alt="스피커">', FULL)
        assert "https://cdn.example.com/a.jpg" in page.markdown
        assert "스피커" in page.markdown

    def test_data_uri_links_are_dropped_too(self) -> None:
        page = html_to_markdown(f'<a href="{self.SVG}">아이콘 받기</a>', FULL)
        assert "아이콘 받기" in page.markdown
        assert "data:" not in page.markdown
