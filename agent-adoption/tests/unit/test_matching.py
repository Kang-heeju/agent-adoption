import pytest

from agent_adoption.matching import TextIndex, markdown_to_text, normalize


class TestNormalize:
    def test_drops_spaces_case_and_thousands_separators(self) -> None:
        assert normalize("판매가 16,990 원") == "판매가16990원"
        assert normalize("190 mL") == "190ml"

    def test_folds_full_width_characters(self) -> None:
        full_width = "\uff11\uff16\uff0c\uff19\uff19\uff10원"  # "16,990원" in full-width
        assert normalize(full_width) == "16990원"

    def test_keeps_decimal_points_and_non_thousands_commas(self) -> None:
        assert normalize("5.3") == "5.3"
        assert normalize("S, M, L") == "s,m,l"


class TestTextIndex:
    @pytest.mark.parametrize(
        ("text", "value"),
        [
            ("판매가\n16,990\n원", "16,990원"),
            ("가격: 16990원", "16,990원"),
            ("블루투스5.3 지원", "블루투스 5.3"),
            ("용량 190ML", "190mL"),
        ],
    )
    def test_finds_values_despite_formatting(self, text: str, value: str) -> None:
        assert TextIndex(text).contains(value)

    @pytest.mark.parametrize(
        ("text", "value"),
        [
            ("116,990원", "16,990원"),  # a different, larger number
            ("16,9900원", "16,990원"),
            ("버전 5.35", "5.3"),
            ("15.3인치", "5.3"),
        ],
    )
    def test_numbers_do_not_match_inside_other_numbers(self, text: str, value: str) -> None:
        assert not TextIndex(text).contains(value)

    def test_blank_value_is_never_found(self) -> None:
        assert not TextIndex("아무 텍스트").contains("  ")


class TestMarkdownToText:
    def test_removes_markup_but_keeps_words(self) -> None:
        markdown = (
            "- 판매가*13,320*원\n- \\[매일\\] 두유\n- ~~14,800원~~\n"
            "[상세](https://x.com) ![스펙 이미지](a.jpg)"
        )
        text = markdown_to_text(markdown)
        index = TextIndex(text)
        assert index.contains("13,320원")
        assert index.contains("[매일] 두유")
        assert index.contains("14,800원")
        assert "상세" in text and "스펙 이미지" in text
        assert "https://" not in text
