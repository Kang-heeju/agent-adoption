"""Fake search and collection for competition tests (no network, no browser)."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from agent_adoption.collector import CollectedPage, CollectResult
from agent_adoption.config import CollectConfig
from agent_adoption.models import SearchHit

from ..pages import PageBuilder

BLOCKED_URL = "https://blocked.example.com/p"
FAILING_URL = "https://fails.example.com/p"
EMPTY_URL = "https://empty.example.com/p"  # HTTP 200 with no body
NOT_FOUND_URL = "https://gone.example.com/p"  # HTTP 404


@dataclass
class FakeSearch:
    """Serves `hits` as the first result page and `more` as the second."""

    hits: tuple[SearchHit, ...]
    more: tuple[SearchHit, ...] = ()
    calls: list[tuple[str, int, int]] = field(default_factory=list)

    async def __call__(self, query: str, count: int, start: int = 0) -> tuple[SearchHit, ...]:
        self.calls.append((query, count, start))
        return self.hits if start == 0 else self.more


@dataclass
class FakeCollect:
    """Writes a snapshot per URL under the config's out_dir, like collect_many."""

    pages: PageBuilder
    configs: list[CollectConfig] = field(default_factory=list)
    guards: list[object] = field(default_factory=list)
    requested: list[str] = field(default_factory=list)

    async def __call__(
        self, urls: Sequence[str], config: CollectConfig, guard: object = None
    ) -> list[CollectResult]:
        self.configs.append(config)
        self.guards.append(guard)
        self.requested.extend(urls)
        return [self._one(url, config) for url in urls]

    def _one(self, url: str, config: CollectConfig) -> CollectResult:
        if url == FAILING_URL:
            return CollectResult(url=url, error="내부망·로컬 주소는 분석할 수 없습니다.")
        html = (
            ""
            if url == EMPTY_URL
            else f"<html><body><h1>{url}</h1><p>경쟁 상품 39,000원</p></body></html>"
        )
        directory, snapshot = self.pages.build(
            html,
            None,
            url=url,
            root=config.out_dir,
            blocked=url == BLOCKED_URL,
            status_code=404 if url == NOT_FOUND_URL else 200,
        )
        return CollectResult(url=url, page=CollectedPage(snapshot=snapshot, directory=directory))


def hit(position: int, url: str, title: str = "") -> SearchHit:
    return SearchHit(position=position, title=title or f"결과 {position}", url=url, snippet="요약")
