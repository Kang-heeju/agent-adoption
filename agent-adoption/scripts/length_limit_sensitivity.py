"""How much of the result depends on the 30,000-character limit? No model calls.

Usage (from agent-adoption/):
  uv run python scripts/length_limit_sensitivity.py
  uv run python scripts/length_limit_sensitivity.py --prepare data/limit_check

The measurement input cuts the converted page at 30,000 characters (plan, week 2).
Real fetch tools differ: some read far longer pages. For each evaluation page this
counts how many reviewed facts are present in the text an agent would receive under
other limits, from the same collected HTML. A fact that appears only under a higher
limit was lost to the cut; one that never appears is missing for another reason
(JavaScript, image) and no limit brings it back.

--prepare copies the pages that are cut (original and improved copy) into a folder
with the limit removed, so `agent-adoption compare <folder> --no-adoption` measures
the same before/after pair without a length limit. The main experiment's files are
not touched. Writes eval/length_limit.csv (numbers only).
"""

import argparse
import csv
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from agent_adoption.config import WebFetchConfig
from agent_adoption.matching import TextIndex, markdown_to_text
from agent_adoption.models import GroundTruth
from agent_adoption.store import WEBFETCH_FILE, load_snapshot, truth_path
from agent_adoption.urls import snapshot_key
from agent_adoption.webfetch import html_to_markdown

NO_LIMIT = 10**9
LIMITS = (30_000, 100_000, 400_000, NO_LIMIT)
IMPROVED = Path("improved") / "all"
RAW_FILE = "raw.html"
COPIED = (RAW_FILE, "snapshot.json", "improvement.json")


@dataclass(frozen=True)
class PageLimits:
    number: str
    name: str
    directory: Path
    facts: int
    full_chars: int
    delivered: tuple[int, ...]  # facts present under each of LIMITS
    improved_delivered: int  # facts present in the improved copy under the first limit

    @property
    def cut(self) -> bool:
        return self.full_chars > LIMITS[0]


def convert(directory: Path, limit: int) -> str:
    raw = directory / RAW_FILE
    html = raw.read_text(encoding="utf-8", errors="replace") if raw.exists() else ""
    url = load_snapshot(directory).raw.final_url
    return html_to_markdown(html, WebFetchConfig(max_chars=limit), url=url).markdown


def present(markdown: str, truth: GroundTruth) -> int:
    index = TextIndex(markdown_to_text(markdown))
    return sum(index.contains(fact.value) for fact in truth.facts)


def page_limits(row: dict[str, str], directory: Path, truth: GroundTruth) -> PageLimits:
    improved = directory / IMPROVED
    return PageLimits(
        number=row["번호"],
        name=row["쇼핑몰"],
        directory=directory,
        facts=len(truth.facts),
        full_chars=len(convert(directory, NO_LIMIT)),
        delivered=tuple(present(convert(directory, limit), truth) for limit in LIMITS),
        improved_delivered=present(convert(improved, LIMITS[0]), truth)
        if (improved / RAW_FILE).exists()
        else 0,
    )


def load(eval_set: Path, data: Path, truth_dir: Path) -> list[PageLimits]:
    with eval_set.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    pages = []
    for row in rows:
        found = sorted((data / snapshot_key(row["URL"])).glob("*/comparison.json"))
        truth_file = truth_path(truth_dir, row["URL"])
        if found and truth_file.exists():
            truth = GroundTruth.model_validate_json(truth_file.read_text(encoding="utf-8"))
            pages.append(page_limits(row, found[-1].parent, truth))
    return pages


def limit_label(limit: int) -> str:
    return "제한 없음" if limit == NO_LIMIT else f"{limit:,}자"


def report(pages: list[PageLimits]) -> list[dict[str, str]]:
    columns = ["번호", "쇼핑몰", "정답 수", "변환 결과 글자 수"]
    columns += [f"전달되는 정답 ({limit_label(limit)})" for limit in LIMITS]
    columns.append(f"개선 사본에서 전달되는 정답 ({limit_label(LIMITS[0])})")
    rows = [
        dict(
            zip(
                columns,
                (
                    page.number,
                    page.name,
                    str(page.facts),
                    str(page.full_chars),
                    *(str(count) for count in page.delivered),
                    str(page.improved_delivered),
                ),
                strict=True,
            )
        )
        for page in pages
    ]
    total = sum(page.facts for page in pages)
    print(f"## 길이 제한에 따라 원본에서 전달되는 정답 (페이지 {len(pages)}개, 정답 {total}개)")
    for position, limit in enumerate(LIMITS):
        count = sum(page.delivered[position] for page in pages)
        print(f"- {limit_label(limit)}: {count}/{total} ({count / total * 100:.1f}%)")
    improved = sum(page.improved_delivered for page in pages)
    print(
        f"- 개선 사본, {limit_label(LIMITS[0])}: {improved}/{total} ({improved / total * 100:.1f}%)"
    )
    cut = [page for page in pages if page.cut]
    names = ", ".join(f"{page.name}({page.full_chars:,}자)" for page in cut)
    print(f"- {limit_label(LIMITS[0])}에서 잘리는 페이지 {len(cut)}개: {names}")
    return rows


def prepare(pages: list[PageLimits], target_root: Path) -> None:
    """Copy the cut pages with the limit removed, original and improved copy alike."""
    for page in (page for page in pages if page.cut):
        target = target_root / page.directory.parent.name / page.directory.name
        for source, destination in (
            (page.directory, target),
            (page.directory / IMPROVED, target / IMPROVED),
        ):
            destination.mkdir(parents=True, exist_ok=True)
            for name in COPIED:
                if (source / name).exists():
                    shutil.copy2(source / name, destination / name)
            markdown = convert(source, NO_LIMIT)
            (destination / WEBFETCH_FILE).write_text(markdown, encoding="utf-8")
        print(f"{page.number} {page.name}: {target}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--eval-set", type=Path, default=Path("eval/eval_set.csv"))
    parser.add_argument("--data", type=Path, default=Path("data/eval"))
    parser.add_argument("--truth", type=Path, default=Path("eval/truth"))
    parser.add_argument("--out", default="eval/length_limit.csv", help="빈 값이면 쓰지 않음")
    parser.add_argument("--prepare", type=Path, help="잘리는 페이지를 제한 없이 변환해 둘 폴더")
    args = parser.parse_args()
    pages = load(args.eval_set, args.data, args.truth)
    if not pages:
        print(f"본실험 결과와 정답이 있는 페이지가 없습니다: {args.data}", file=sys.stderr)
        return 1
    rows = report(pages)
    if args.out:
        with Path(args.out).open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"\n{args.out}: {len(rows)}개 페이지")
    if args.prepare:
        print()
        prepare(pages, args.prepare)
    return 0


if __name__ == "__main__":
    sys.exit(main())
