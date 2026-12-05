"""최종보고서(한컴독스)에 넣은 그림을 만든다. SVG와 PNG를 이 폴더에 쓴다.

agent-adoption/에서 실행:
  uv run python ../docs/figures/report/make_figures.py ../docs/figures/report

수치는 eval/main_results.csv와 docs/result-report.md(12/3 보강 반영)에서 옮겼다.
화면 캡처(fig2a, fig2b)는 예시 리포트를 찍는다. 먼저 frontend/에서
`bunx vite preview --port 5199 --host 127.0.0.1`을 띄워야 하고, 서버가 없으면 건너뛴다.
"""

import csv
import sys
from html import escape
from pathlib import Path

from PIL import Image, ImageOps
from playwright.sync_api import sync_playwright

ROOT = Path.cwd()
OUT = Path(sys.argv[1])
INK, INK_2, MUTED, RULE, RULE_STRONG = "#16181b", "#3b3f45", "#5c6168", "#e3e5df", "#c5c8c1"
BEFORE, AFTER, SOFT = "#6f747b", "#2440e0", "#f1f2ee"
FONT = "'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif"
W = 720
RING = 'stroke="#ffffff" stroke-width="2"'


def text(x, y, s, *, size=13, fill=INK, **extra):
    attrs = "".join(f' {k.replace("_", "-")}="{v}"' for k, v in extra.items())
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}"{attrs}>{escape(s)}</text>'


def line(x1, y1, x2, y2, stroke=RULE, width=1.0):
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
        f'stroke="{stroke}" stroke-width="{width}"/>'
    )


def svg(height, parts, label):
    defs = (
        '<defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" '
        f'patternTransform="rotate(45)"><rect width="6" height="6" fill="#ffffff"/>'
        f'<line x1="0" y1="0" x2="0" y2="6" stroke="{INK}" stroke-width="1.6"/></pattern></defs>'
    )
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" width="{W}" '
        f'height="{height}" font-family="{FONT}" role="img" aria-label="{escape(label)}">'
        f'{defs}<rect width="{W}" height="{height}" fill="#ffffff"/>'
    )
    return head + "\n".join(parts) + "</svg>\n"


def dumbbell(left, width, y, before, after):
    start, end = (left + width * v / 100 for v in (before, after))
    if abs(end - start) < 1:
        return [
            f'<circle cx="{end:.1f}" cy="{y:.1f}" r="4.5" fill="{BEFORE}" '
            f'stroke="{AFTER}" stroke-width="2"/>'
        ]
    return [
        line(start, y, end, y, AFTER, 2),
        f'<circle cx="{start:.1f}" cy="{y:.1f}" r="5" fill="{BEFORE}" {RING}/>',
        f'<circle cx="{end:.1f}" cy="{y:.1f}" r="5" fill="{AFTER}" {RING}/>',
    ]


def legend(x, y):
    parts = []
    for dx, fill, label in ((0, BEFORE, "원본"), (58, AFTER, "개선 후")):
        parts.append(f'<circle cx="{x + dx + 5}" cy="{y - 4}" r="5" fill="{fill}"/>')
        parts.append(text(x + dx + 15, y, label, size=12, fill=INK_2))
    parts.append(
        f'<circle cx="{x + 137}" cy="{y - 4}" r="4.5" fill="{BEFORE}" stroke="{AFTER}" '
        'stroke-width="2"/>'
    )
    parts.append(text(x + 147, y, "변화 없음", size=12, fill=INK_2))
    return parts


def percent_axis(left, width, top, bottom, title=None):
    parts = [text(left, top - 34, title, size=14, font_weight="600")] if title else []
    for p in (0, 50, 100):
        x = left + width * p / 100
        parts.append(line(x, top, x, bottom))
        parts.append(text(x, top - 7, f"{p}%", size=11, fill=MUTED, text_anchor="middle"))
    return parts


def main_results():
    with (ROOT / "eval" / "main_results.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    pages = sorted(
        (
            (
                r["쇼핑몰"].split(" (")[0],
                float(r["인지 정확도 전(%)"]),
                float(r["인지 정확도 후(%)"]),
                float(r["채택률 전(%)"]),
                float(r["채택률 후(%)"]),
            )
            for r in rows
        ),
        key=lambda p: (p[1], p[2]),
    )
    row, top = 25, 84
    height = top + row * len(pages) + 40
    a_left, d_left, width = 138, 438, 190
    bottom = top + row * len(pages) - 10
    parts = percent_axis(a_left, width, top - 8, bottom, "인지 정확도")
    parts += percent_axis(d_left, width, top - 8, bottom, "채택률")
    parts += legend(12, 24)
    for i, (mall, ab, aa, db, da) in enumerate(pages):
        y = top + row * i + 6
        if i:
            parts.append(line(12, y - row / 2, W - 12, y - row / 2, RULE, 0.6))
        parts.append(text(12, y + 4.5, mall, size=12.5))
        parts += dumbbell(a_left, width, y, ab, aa)
        parts.append(text(a_left + width + 12, y + 4.5, f"{ab:.0f} → {aa:.0f}", size=12, fill=INK_2))
        parts += dumbbell(d_left, width, y, db, da)
        parts.append(text(d_left + width + 12, y + 4.5, f"{db:.0f} → {da:.0f}", size=12, fill=INK_2))
    parts.append(line(12, bottom + 10, W - 12, bottom + 10, RULE_STRONG))
    note = "원본의 인지 정확도가 낮은 순. 숫자는 % (원본 → 개선 후), 페이지마다 수정 전후 30회."
    parts.append(text(12, height - 12, note, size=11.5, fill=MUTED))
    return svg(height, parts, "본실험 19개 페이지의 인지 정확도와 채택률, 원본과 개선 후")


def pipeline():
    bw, bh, gap = 122, 62, 22
    xs = [12 + i * (bw + gap) for i in range(5)]
    rows = (
        (
            64,
            (
                ("", "URL 입력", "상품 상세페이지", INK),
                ("1", "수집", "원본 HTML · 화면", INK),
                ("2", "web fetch 재현", "마크다운 · 30,000자", INK),
                ("3", "정답 추출", "가격·스펙, 사람 검수", INK),
                ("4", "정적 검사", "전달 여부 · 손실 원인", INK),
            ),
        ),
        (
            204,
            (
                ("5·6", "원본 측정", "인지 정확도 · 채택률", INK),
                ("7", "개선 사본", "표현만 수정", AFTER),
                ("", "사실 불변 검사", "통과한 사본만", AFTER),
                ("8", "재측정", "같은 질문 · 같은 경쟁", AFTER),
                ("", "리포트", "전후 비교 · 진단", INK),
            ),
        ),
    )
    parts = [
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
        f'fill="{INK_2}"/></marker></defs>'
    ]
    groups = (
        (xs[1], xs[3] + bw, 44, "수집과 정답"),
        (xs[4], xs[4] + bw, 44, "진단"),
        (xs[0], xs[0] + bw, 184, "측정"),
        (xs[1], xs[2] + bw, 184, "개선"),
        (xs[3], xs[3] + bw, 184, "재측정"),
    )
    for x1, x2, y, label in groups:
        parts.append(line(x1, y + 8, x2, y + 8, RULE_STRONG))
        parts.append(text(x1, y, label, size=11.5, fill=MUTED, font_weight="600"))
    for y, boxes in rows:
        for i, (num, title, sub, color) in enumerate(boxes):
            x = xs[i]
            parts.append(
                f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="6" fill="#ffffff" '
                f'stroke="{color}" stroke-width="1.2"/>'
            )
            label = f"{num}  {title}" if num else title
            parts.append(text(x + 10, y + 25, label, size=13, fill=color, font_weight="600"))
            parts.append(text(x + 10, y + 45, sub, size=11, fill=MUTED))
            if i < 4:
                parts.append(
                    f'<line x1="{x + bw + 3}" y1="{y + bh / 2}" x2="{xs[i + 1] - 3}" '
                    f'y2="{y + bh / 2}" stroke="{INK_2}" stroke-width="1.2" marker-end="url(#arrow)"/>'
                )
    turn_x, mid = xs[4] + bw / 2, 156
    start = xs[0] + bw / 2
    parts.append(
        f'<path d="M{turn_x},{64 + bh + 3} V{mid} H{start} V{204 - 21}" fill="none" '
        f'stroke="{INK_2}" stroke-width="1.2" marker-end="url(#arrow)"/>'
    )
    parts.append(
        text(12, 296, "파란 테두리: 개선 사본에 대한 단계. 실제 사이트는 건드리지 않는다.", size=11.5, fill=MUTED)
    )
    return svg(310, parts, "시스템 처리 흐름: 수집, web fetch 재현, 정답 추출, 정적 검사, 측정, 개선, 재측정")


def causes():
    parts = [text(12, 26, "원본 오답 2,702개의 원인 (본실험, 문항 수)", size=14, font_weight="600")]
    rows = (
        ("길이 제한에 잘림", 951, True),
        ("이미지에만 있음", 750, True),
        ("JavaScript 의존", 659, True),
        ("전달됐지만 오답", 252, False),
        ("변환 중 손실", 60, True),
        ("찾지 못함", 30, True),
    )
    left, width, top, row = 150, 430, 46, 26
    for i, (label, value, lost) in enumerate(rows):
        y = top + row * i
        parts.append(text(12, y + 13, label, size=12.5))
        fill = "url(#hatch)" if lost else INK
        w = width * value / 1000
        extra = f' stroke="{INK}" stroke-width="1"' if lost else ""
        parts.append(f'<rect x="{left}" y="{y + 2}" width="{w:.1f}" height="14" fill="{fill}"{extra}/>')
        share = f"{value:,} ({value / 2702 * 100:.0f}%)"
        parts.append(text(left + w + 8, y + 13.5, share, size=12, fill=INK_2))
    y0 = top + row * len(rows) + 34
    parts.append(line(12, y0 - 26, W - 12, y0 - 26, RULE_STRONG))
    parts.append(text(12, y0, "에이전트에게 전달되는 정답 (205개 중)", size=14, font_weight="600"))
    rows2 = (("원본, 30,000자 제한", 117), ("원본, 길이 제한 없음", 151), ("개선 사본, 30,000자 제한", 203))
    for i, (label, value) in enumerate(rows2):
        y = y0 + 20 + row * i
        parts.append(text(12, y + 13, label, size=12.5))
        full = width
        w = full * value / 205
        parts.append(
            f'<rect x="{left + 28}" y="{y + 2}" width="{full - 28}" height="14" fill="url(#hatch)" '
            f'stroke="{INK}" stroke-width="1"/>'
        )
        parts.append(f'<rect x="{left + 28}" y="{y + 2}" width="{w - 28:.1f}" height="14" fill="{INK}"/>')
        parts.append(
            text(left + full + 8, y + 13.5, f"{value} ({value / 205 * 100:.0f}%)", size=12, fill=INK_2)
        )
    yl = y0 + 20 + row * len(rows2) + 22
    parts.append(f'<rect x="12" y="{yl - 11}" width="22" height="12" fill="{INK}"/>')
    parts.append(text(40, yl, "에이전트에게 전달됨", size=11.5, fill=INK_2))
    parts.append(
        f'<rect x="170" y="{yl - 11}" width="22" height="12" fill="url(#hatch)" stroke="{INK}" '
        'stroke-width="1"/>'
    )
    parts.append(text(198, yl, "도중에 사라짐 (전달되지 않음)", size=11.5, fill=INK_2))
    return svg(yl + 16, parts, "원본 오답의 원인별 수와 길이 제한에 따라 전달되는 정답 수")


def forest():
    left, width, lo, hi = 250, 300, -10, 60
    x = lambda v: left + width * (v - lo) / (hi - lo)  # noqa: E731
    groups = (
        (
            "인지 정확도의 변화 (19개 페이지 평균)",
            (
                ("본실험 (저가 모델, 30,000자)", 36.1, 19.3, 52.8, AFTER),
                ("길이 제한 없음", 23.1, 11.6, 34.6, AFTER),
                ("중급 모델", 35.9, 18.8, 52.9, AFTER),
            ),
        ),
        (
            "채택률의 변화 (18개 페이지 평균)",
            (
                ("본실험 (저가 모델)", 9.6, -2.7, 22.0, AFTER),
                ("중급 모델", 14.8, -1.9, 31.5, AFTER),
                ("원본을 그대로 다시 측정", -0.7, -3.3, 1.8, BEFORE),
            ),
        ),
    )
    parts, y, row = [], 22, 28
    top = 40
    total_rows = sum(len(g[1]) for g in groups)
    bottom = top + 34 * len(groups) + row * total_rows + 2
    for v in (0, 20, 40, 60):
        parts.append(line(x(v), top, x(v), bottom, INK_2 if v == 0 else RULE, 1.2 if v == 0 else 1))
        parts.append(text(x(v), top - 7, f"{v:+d}%p" if v else "0", size=11, fill=MUTED, text_anchor="middle"))
    y = top
    for title, rows in groups:
        y += 22
        parts.append(text(12, y, title, size=13, font_weight="600"))
        y += 12
        for label, mean, low, high, color in rows:
            cy = y + row / 2
            parts.append(text(24, cy + 4.5, label, size=12.5))
            parts.append(line(x(low), cy, x(high), cy, color, 2))
            for edge in (low, high):
                parts.append(line(x(edge), cy - 4, x(edge), cy + 4, color, 2))
            parts.append(f'<circle cx="{x(mean):.1f}" cy="{cy:.1f}" r="5" fill="{color}" {RING}/>')
            value = f"{mean:+.1f}%p ({low:+.1f} – {high:+.1f})".replace("-", "−")
            parts.append(text(left + width + 14, cy + 4.5, value, size=12, fill=INK_2))
            y += row
    parts.append(line(12, bottom + 10, W - 12, bottom + 10, RULE_STRONG))
    note = "점: 페이지 평균 변화, 선: 95% t 구간. 구간이 0을 지나면 평균 효과를 확정할 수 없다."
    parts.append(text(12, bottom + 30, note, size=11.5, fill=MUTED))
    return svg(bottom + 42, parts, "조건별 인지 정확도와 채택률 변화의 평균과 95% 구간")


def fix_types():
    rows = (
        ("요약 문장", "19개 페이지", 56, 88),
        ("숨은 정보 텍스트화", "14개", 46, 72),
        ("핵심 정보 앞쪽 배치", "5개", 24, 75),
        ("JSON-LD", "4개", 9, 9),
        ("meta description", "3개", 22, 22),
    )
    left, width, top, row = 250, 300, 64, 30
    bottom = top + row * len(rows) - 6
    parts = legend(12, 24)
    parts += percent_axis(left, width, top - 8, bottom)
    for i, (label, pages, before, after) in enumerate(rows):
        y = top + row * i + 8
        if i:
            parts.append(line(12, y - row / 2, W - 12, y - row / 2, RULE, 0.6))
        parts.append(text(12, y + 4.5, label, size=12.5))
        parts.append(text(160, y + 4.5, pages, size=11.5, fill=MUTED))
        parts += dumbbell(left, width, y, before, after)
        parts.append(text(left + width + 14, y + 4.5, f"{before}% → {after}%", size=12, fill=INK_2))
    parts.append(line(12, bottom + 10, W - 12, bottom + 10, RULE_STRONG))
    note = "수정을 하나만 적용한 사본의 인지 정확도 (적용된 페이지의 합, 저가 모델 10회)."
    parts.append(text(12, bottom + 30, note, size=11.5, fill=MUTED))
    return svg(bottom + 42, parts, "수정 유형별 인지 정확도 변화")


SCREEN_URL = "http://127.0.0.1:5199/?demo=1"
# (탭 이름, 자를 영역(2배율 픽셀), 파일 이름). 탭 이름이 None이면 첫 화면(개요)이다.
SCREENS = (
    (None, (70, 215, 1930, 1035), "fig2a_report_summary.png"),
    ("정보 손실", (70, 1060, 1930, 2215), "fig2b_report_loss.png"),
)


def screens(browser):
    page = browser.new_page(viewport={"width": 1000, "height": 900}, device_scale_factor=2)
    try:
        page.goto(SCREEN_URL, wait_until="networkidle", timeout=5000)
    except Exception as error:  # 서버가 없으면 캡처만 건너뛴다
        print(f"화면 캡처 건너뜀: {error.__class__.__name__}")
        return
    for tab, box, name in SCREENS:
        if tab:
            page.get_by_role("tab", name=tab).click()
        page.wait_for_timeout(600)
        full = OUT / f"_{name}"
        page.screenshot(path=str(full), full_page=True)
        image = ImageOps.expand(Image.open(full).convert("RGB").crop(box), border=2, fill=RULE_STRONG)
        image.save(OUT / name, optimize=True)
        full.unlink()
        print(name)


FIGURES = {
    "fig1_pipeline": pipeline,
    "fig3_main_results": main_results,
    "fig4_causes": causes,
    "fig5_robustness": forest,
    "fig6_fix_types": fix_types,
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        screens(browser)
        page = browser.new_page(device_scale_factor=3)
        for name, build in FIGURES.items():
            markup = build()
            (OUT / f"{name}.svg").write_text(markup, encoding="utf-8")
            page.set_content(f'<body style="margin:0">{markup}</body>')
            page.locator("svg").screenshot(path=str(OUT / f"{name}.png"))
            print(name)
        browser.close()


if __name__ == "__main__":
    main()
