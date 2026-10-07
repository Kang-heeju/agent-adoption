"""Compare web fetch settings on the dev samples: how many recoverable facts survive.

Usage (from agent-adoption/): uv run python scripts/compare_webfetch.py data/snapshots

"Recoverable" facts are those in the raw HTML text, i.e. reachable without
JavaScript; no web fetch setting can bring back the others. Dev samples only:
never tune on the evaluation set (plan rule 6).
"""

import sys
from dataclasses import dataclass
from pathlib import Path

from agent_adoption.checks.page_texts import PageTexts, load_page_texts
from agent_adoption.config import WebFetchConfig
from agent_adoption.matching import TextIndex, markdown_to_text
from agent_adoption.models import ExtractionMode, Fact, GroundTruth
from agent_adoption.store import load_snapshot
from agent_adoption.urls import snapshot_key
from agent_adoption.webfetch import html_to_markdown

TRUTH_DIR = Path("samples/dev_truth")
LIMITS = (10_000, 20_000, 30_000, 50_000, 100_000)


@dataclass(frozen=True)
class DevPage:
    truth: GroundTruth
    texts: PageTexts
    recoverable: tuple[Fact, ...]


def load_dev_pages(snapshot_root: Path) -> list[DevPage]:
    pages = []
    for truth_file in sorted(TRUTH_DIR.glob("*.json")):
        truth = GroundTruth.model_validate_json(truth_file.read_text(encoding="utf-8"))
        directory = sorted((snapshot_root / snapshot_key(truth.url)).glob("*"))[-1]
        texts = load_page_texts(directory, load_snapshot(directory))
        raw_text = TextIndex(texts.raw_text)
        recoverable = tuple(fact for fact in truth.facts if raw_text.contains(fact.value))
        pages.append(DevPage(truth, texts, recoverable))
    return pages


def kept_facts(page: DevPage, config: WebFetchConfig) -> tuple[int, int, bool]:
    converted = html_to_markdown(page.texts.raw_html or "", config)
    index = TextIndex(markdown_to_text(converted.markdown))
    kept = sum(index.contains(fact.value) for fact in page.recoverable)
    return kept, len(converted.markdown), converted.truncated


def main(snapshot_root: Path) -> None:
    pages = load_dev_pages(snapshot_root)
    for page in pages:
        js_only = [fact.key for fact in page.truth.facts if fact not in page.recoverable]
        print(
            f"{page.truth.url[:50]:50} recoverable {len(page.recoverable)}/"
            f"{len(page.truth.facts)}  JS only: {js_only}"
        )
    print()
    for mode in ExtractionMode:
        for limit in LIMITS:
            results = [
                kept_facts(page, WebFetchConfig(mode=mode, max_chars=limit)) for page in pages
            ]
            cells = [
                f"{kept}/{len(page.recoverable)} {chars // 1000:>3}k{'*' if cut else ' '}"
                for page, (kept, chars, cut) in zip(pages, results, strict=True)
            ]
            total = sum(kept for kept, _, _ in results)
            possible = sum(len(page.recoverable) for page in pages)
            print(f"{mode.value:13} {limit:>7} | {' | '.join(cells)} | {total}/{possible}")
    print("\n* = cut by the length limit")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
