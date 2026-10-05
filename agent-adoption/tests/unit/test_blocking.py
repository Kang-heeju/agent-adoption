import pytest

from agent_adoption.blocking import detect_block


@pytest.mark.parametrize("status", [401, 403, 407, 429, 451])
def test_refusal_status_codes_mean_blocked(status: int) -> None:
    verdict = detect_block(status, {}, "<html></html>")
    assert verdict.blocked is True
    assert str(status) in (verdict.reason or "")


def test_normal_page_is_not_blocked() -> None:
    verdict = detect_block(200, {}, "<html><title>상품</title><body>89,000원</body></html>")
    assert verdict.blocked is False
    assert verdict.reason is None


def test_not_found_is_an_error_status_not_a_block() -> None:
    assert detect_block(404, {}, "<html><title>404</title></html>").blocked is False


@pytest.mark.parametrize(
    "title",
    ["Just a moment...", "Attention Required! | Cloudflare", "Access Denied", "보안 확인"],
)
def test_challenge_page_titles_mean_blocked_even_with_200(title: str) -> None:
    verdict = detect_block(200, {}, f"<html><head><title>{title}</title></head></html>")
    assert verdict.blocked is True
    assert "챌린지" in (verdict.reason or "")


def test_cloudflare_mitigation_header_means_blocked() -> None:
    verdict = detect_block(200, {"cf-mitigated": "challenge"}, "<html></html>")
    assert verdict.blocked is True


def test_short_page_with_challenge_script_marker_is_blocked() -> None:
    body = '<html><body><script src="/cdn-cgi/challenge-platform/h/b"></script></body></html>'
    assert detect_block(503, {}, body).blocked is True


def test_long_product_page_mentioning_captcha_is_not_blocked() -> None:
    """Real product pages can embed reCAPTCHA for login forms; size guards false positives."""
    body = "<html><body>" + "상품 설명 " * 5000 + "<div class='g-recaptcha'></div></body></html>"
    assert detect_block(200, {}, body).blocked is False


def test_plain_503_without_challenge_signs_is_not_a_block() -> None:
    assert detect_block(503, {}, "<html><title>점검 중</title></html>").blocked is False
