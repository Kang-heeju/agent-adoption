"""Figure of the main experiment: before and after per page, as one SVG.

Usage (from agent-adoption/):
  uv run python scripts/plot_main_results.py            # -> ../docs/figures/main_results.svg

Reads eval/main_results.csv (the committed numbers) and draws, per page, a dot for the
original and a dot for the improved copy on a 0-100% scale: accuracy on the left,
adoption on the right. No plotting library: the SVG is written by hand so the figure
keeps the screen's marks (gray = original, cobalt = improved, see frontend/README.md).
"""

import argparse
import csv
import sys
from dataclasses import dataclass
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "eval" / "main_results.csv"
TARGET = ROOT.parent / "docs" / "figures" / "main_results.svg"

INK, INK_2, MUTED, RULE, RULE_STRONG = "#16181b", "#3b3f45", "#5c6168", "#e3e5df", "#c5c8c1"
BEFORE, AFTER = "#6f747b", "#2440e0"
FONT = "'IBM Plex Sans KR', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif"
ALPHA = 0.05

WIDTH, ROW, TOP, BOTTOM = 980, 26, 92, 44
NAME_X = 16
PANELS = ((178, 280), (598, 280))  # (left edge, width) of the accuracy and adoption scales
VALUE_GAP = 16


@dataclass(frozen=True)
class Shift:
    before: float
    after: float
    significant: bool


@dataclass(frozen=True)
class Page:
    mall: str
    accuracy: Shift
    adoption: Shift


def csv_significant(p_values: str, improved: str, worsened: str) -> bool | None:
    """Significant improvement by the CSV. None: several queries, whose pairs it pools."""
    values = [float(part) for part in p_values.split("/") if part.strip()]
    if len(values) > 1:
        return None
    return bool(values) and values[0] < ALPHA and int(improved) > int(worsened)


def _bold(p_values: str, improved: str, worsened: str) -> bool:
    return csv_significant(p_values, improved, worsened) is True


def read_pages(path: Path) -> list[Page]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    pages = [
        Page(
            mall=row["쇼핑몰"].split(" (")[0],
            accuracy=Shift(
                float(row["인지 정확도 전(%)"]),
                float(row["인지 정확도 후(%)"]),
                _bold(row["정확도 p"], row["정확도 개선 쌍"], row["정확도 악화 쌍"]),
            ),
            adoption=Shift(
                float(row["채택률 전(%)"]),
                float(row["채택률 후(%)"]),
                _bold(row["채택 p"], row["채택 개선 쌍"], row["채택 악화 쌍"]),
            ),
        )
        for row in rows
    ]
    return sorted(pages, key=lambda page: (page.accuracy.before, page.accuracy.after))


def _text(x: float, y: float, text: str, *, size: int = 13, fill: str = INK, **extra: str) -> str:
    attrs = "".join(f' {key.replace("_", "-")}="{value}"' for key, value in extra.items())
    place = f'x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}"'
    return f"<text {place}{attrs}>{escape(text)}</text>"


def _axis(left: int, width: int, top: float, bottom: float, title: str) -> list[str]:
    parts = [_text(left, 34, title, size=15, font_weight="600")]
    for percent in (0, 50, 100):
        x = left + width * percent / 100
        parts.append(
            f'<line x1="{x:.1f}" y1="{top:.1f}" x2="{x:.1f}" y2="{bottom:.1f}" stroke="{RULE}"/>'
        )
        parts.append(_text(x, top - 8, f"{percent}%", size=12, fill=MUTED, text_anchor="middle"))
    return parts


def _unchanged(x: float, y: float) -> str:
    """One gray dot with a cobalt rim: the improved copy scored the same."""
    return (
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{BEFORE}" '
        f'stroke="{AFTER}" stroke-width="2"/>'
    )


def _dumbbell(left: int, width: int, y: float, shift: Shift) -> list[str]:
    start, end = (left + width * value / 100 for value in (shift.before, shift.after))
    ring = 'stroke="#ffffff" stroke-width="2"'
    if abs(end - start) < 1:
        parts = [_unchanged(end, y)]
    else:
        parts = [
            f'<line x1="{start:.1f}" y1="{y:.1f}" x2="{end:.1f}" y2="{y:.1f}" '
            f'stroke="{AFTER}" stroke-width="2"/>',
            f'<circle cx="{start:.1f}" cy="{y:.1f}" r="5" fill="{BEFORE}" {ring}/>',
            f'<circle cx="{end:.1f}" cy="{y:.1f}" r="5" fill="{AFTER}" {ring}/>',
        ]
    label = f"{shift.before:.0f} → {shift.after:.0f}"
    weight = "600" if shift.significant else "400"
    fill = INK if shift.significant else MUTED
    parts.append(_text(left + width + VALUE_GAP, y + 4.5, label, fill=fill, font_weight=weight))
    return parts


def render(pages: list[Page]) -> str:
    height = TOP + ROW * len(pages) + BOTTOM
    top, bottom = TOP - 6, TOP + ROW * len(pages) - 8
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" '
        f'height="{height}" font-family="{FONT}" role="img" '
        f'aria-label="본실험 {len(pages)}개 페이지의 인지 정확도와 채택률, 원본과 개선 후">',
        f'<rect width="{WIDTH}" height="{height}" fill="#ffffff"/>',
    ]
    parts += _axis(*PANELS[0], top, bottom, "인지 정확도")
    parts += _axis(*PANELS[1], top, bottom, "채택률")
    legend_y = 56
    for x, fill, label in ((PANELS[0][0], BEFORE, "원본"), (PANELS[0][0] + 64, AFTER, "개선 후")):
        parts.append(f'<circle cx="{x + 5}" cy="{legend_y - 4}" r="5" fill="{fill}"/>')
        parts.append(_text(x + 16, legend_y, label, size=12, fill=INK_2))
    parts.append(_unchanged(PANELS[0][0] + 145, legend_y - 4))
    parts.append(_text(PANELS[0][0] + 156, legend_y, "변화 없음", size=12, fill=INK_2))
    note = "굵은 숫자: 짝지은 검정에서 유의 (p < 0.05)"
    parts.append(_text(PANELS[0][0] + 240, legend_y, note, size=12, fill=INK_2))
    for index, page in enumerate(pages):
        y = TOP + ROW * index + 8
        if index:
            parts.append(
                f'<line x1="{NAME_X}" y1="{y - ROW / 2:.1f}" x2="{WIDTH - NAME_X}" '
                f'y2="{y - ROW / 2:.1f}" stroke="{RULE}" stroke-width="0.6"/>'
            )
        parts.append(_text(NAME_X, y + 4.5, page.mall))
        parts += _dumbbell(*PANELS[0], y, page.accuracy)
        parts += _dumbbell(*PANELS[1], y, page.adoption)
    parts.append(
        f'<line x1="{NAME_X}" y1="{bottom + 10:.1f}" x2="{WIDTH - NAME_X}" y2="{bottom + 10:.1f}" '
        f'stroke="{RULE_STRONG}"/>'
    )
    note = "인지 정확도 원본이 낮은 순. 숫자는 % (원본 → 개선 후), 페이지마다 수정 전후 30회."
    parts.append(_text(NAME_X, height - 14, note, size=12, fill=MUTED))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, default=TARGET)
    args = parser.parse_args()
    if not args.source.is_file():
        print(
            f"{args.source}가 없습니다 (scripts/export_main_results.py로 만듭니다).",
            file=sys.stderr,
        )
        return 1
    pages = read_pages(args.source)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(pages), encoding="utf-8")
    print(f"{args.out}: {len(pages)}개 페이지")
    return 0


if __name__ == "__main__":
    sys.exit(main())
