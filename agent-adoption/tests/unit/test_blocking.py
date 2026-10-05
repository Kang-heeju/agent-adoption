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


PRODUCT_TEXT = "<p>" + "블루투스 스피커 상세 설명 출력 10W 재생 8시간 " * 100 + "</p>"
CF_DETECTION_SCRIPT = '<script src="/cdn-cgi/challenge-platform/scripts/jsd/main.js"></script>'


def test_product_page_with_challenge_markers_is_not_blocked() -> None:
    """Weak signals only count on thin pages: real products have plenty of visible text."""
    body = (
        f"<html><body>{PRODUCT_TEXT}<div id='px-captcha'></div>{CF_DETECTION_SCRIPT}</body></html>"
    )
    assert detect_block(200, {}, body).blocked is False


def test_cloudflare_detection_script_alone_is_not_a_block() -> None:
    # Cloudflare injects this into normal pages too; an SPA shell is thin but not blocked.
    body = f"<html><body><div id='root'></div>{CF_DETECTION_SCRIPT}</body></html>"
    assert detect_block(200, {}, body).blocked is False


def test_product_whose_title_starts_like_a_challenge_is_not_blocked() -> None:
    body = f"<html><title>Just a Moment 사진집 - 알라딘</title><body>{PRODUCT_TEXT}</body></html>"
    assert detect_block(200, {}, body).blocked is False


def test_challenge_page_padded_with_styles_is_still_blocked() -> None:
    style = "<style>" + ".x{color:red}" * 3000 + "</style>"
    body = f"<html><head>{style}</head><body><div id='px-captcha'></div>잠시만요</body></html>"
    assert len(body) > 20_000
    assert detect_block(200, {}, body).blocked is True


def test_plain_503_without_challenge_signs_is_not_a_block() -> None:
    assert detect_block(503, {}, "<html><title>점검 중</title></html>").blocked is False
