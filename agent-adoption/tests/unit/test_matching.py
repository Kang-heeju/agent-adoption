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

    @pytest.mark.parametrize(
        ("text", "value"),
        [("최대 10Wh", "10W"), ("길이 1mm", "1m"), ("XS, M, XL", "S"), ("GS600BK", "GS600B")],
    )
    def test_latin_units_and_codes_do_not_match_inside_longer_words(
        self, text: str, value: str
    ) -> None:
        assert not TextIndex(text).contains(value)

    @pytest.mark.parametrize(
        ("text", "value"),
        [("190mL x 24개", "190mL"), ("USB충전식", "USB충전"), ("GS600B CAMPING", "GS600B")],
    )
    def test_latin_words_still_match_before_spaces_and_korean(self, text: str, value: str) -> None:
        assert TextIndex(text).contains(value)

    @pytest.mark.parametrize(
        ("text", "value"),
        [
            ("모델명 MW41545_5017880790\n24,900원", "MW41545_5017880790"),
            ("블루투스 5.3\n10W", "블루투스 5.3"),
            ("용량 190\n24개입", "190"),
        ],
    )
    def test_numbers_on_separate_lines_stay_separate(self, text: str, value: str) -> None:
        """Dropping whitespace must not glue a value to the next line's number."""
        assert TextIndex(text).contains(value)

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


@pytest.mark.parametrize(
    ("markdown", "value"),
    [
        ("- 크기 128\\*188mm (B6)", "128*188mm (B6)"),  # markdownify escapes a literal asterisk
        ("- 크기 128*188mm (B6)", "128*188mm (B6)"),  # an asterisk between digits is a times sign
        ("**판매가** *13,500원*", "13,500원"),  # emphasis markers still go
        ("가격 ~~15,000원~~ 13,500원", "15,000원"),
        ("파일명 a\\_b\\_c", "a_b_c"),
    ],
)
def test_markdown_markup_goes_but_literal_characters_stay(markdown: str, value: str) -> None:
    """A size written "128*188mm" was read as lost in conversion: every asterisk,
    escaped or not, was dropped as emphasis."""
    assert TextIndex(markdown_to_text(markdown)).contains(value)
