from agent_adoption.charsets import decode_text

KOREAN = "# 롯데하이마트\n상품 안내"


def test_plain_text_honours_a_declared_charset() -> None:
    assert decode_text(KOREAN.encode("cp949"), "euc-kr") == KOREAN


def test_undeclared_korean_legacy_encoding_is_recognised() -> None:
    assert decode_text(KOREAN.encode("cp949"), None) == KOREAN


def test_utf8_is_preferred_and_the_bom_dropped() -> None:
    assert decode_text(KOREAN.encode("utf-8"), None) == KOREAN
    assert decode_text(b"\xef\xbb\xbf" + KOREAN.encode("utf-8"), None) == KOREAN


def test_garbage_never_raises() -> None:
    assert decode_text(b"User-agent: *\n\xff\xfe\xfd", "no-such-charset").startswith("User-agent")
