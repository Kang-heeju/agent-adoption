"""The evaluation set as one public CSV: URL, query and reviewed answers.

Usage (from agent-adoption/):
  uv run python scripts/export_public_eval_set.py      # -> eval/public_eval_set.csv

One row per answer item of each evaluation page: the page (number, mall, category, URL),
the shopping query asked about it, and the item (label, question, answer). A page with
several queries repeats its items once per query, so no query is dropped. Only what is
already committed is read (eval/eval_set.csv, eval/truth, eval/queries). No collected
page is read or copied, so the file can be published.
A page without a truth file or a query is reported and left out.
"""

import csv
import sys
from pathlib import Path

from agent_adoption.models import GroundTruth
from agent_adoption.store import find_queries, truth_path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "eval"
OUT = EVAL / "public_eval_set.csv"

COLUMNS = (
    "번호",
    "쇼핑몰",
    "카테고리",
    "URL",
    "질의",
    "검색어",
    "항목",
    "질문",
    "정답",
    "이미지에만 있음",
    "사람 검수",
)


def page_rows(page: dict[str, str], truth_dir: Path, queries_dir: Path) -> list[dict[str, str]]:
    """Rows of one page, empty when its truth or query is missing."""
    url = page["URL"]
    truth_file = truth_path(truth_dir, url)
    queries = find_queries(url, queries_dir)
    if not truth_file.is_file() or queries is None or not queries.queries:
        return []
    truth = GroundTruth.model_validate_json(truth_file.read_text(encoding="utf-8"))
    return [
        {
            "번호": page["번호"],
            "쇼핑몰": page["쇼핑몰"],
            "카테고리": page.get("카테고리", ""),
            "URL": url,
            "질의": query.text,
            "검색어": query.search_terms or "",
            "항목": fact.label,
            "질문": fact.question,
            "정답": fact.value,
            "이미지에만 있음": "O" if fact.from_image else "",
            "사람 검수": "O" if fact.reviewed else "",
        }
        for query in queries.queries
        for fact in truth.facts
    ]


def export(eval_dir: Path, out: Path) -> tuple[int, list[str]]:
    """Writes the CSV. Returns the number of pages written and the pages left out."""
    with (eval_dir / "eval_set.csv").open(encoding="utf-8-sig", newline="") as file:
        pages = list(csv.DictReader(file))
    rows: list[dict[str, str]] = []
    missing: list[str] = []
    for page in pages:
        found = page_rows(page, eval_dir / "truth", eval_dir / "queries")
        if not found:
            missing.append(f"{page['번호']} {page['쇼핑몰']}")
        rows += found
    with out.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return len(pages) - len(missing), missing


def main() -> int:
    written, missing = export(EVAL, OUT)
    print(f"{OUT}: 페이지 {written}개")
    for page in missing:
        print(f"정답이나 질의가 없어 뺌: {page}", file=sys.stderr)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
