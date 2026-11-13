"""Freeze the competition for one query: search once, collect every result page.

Search results change daily, so before/after comparisons are only fair against
a field captured once (plan: 고정 저장). An arena is never silently re-searched:
building one that exists raises unless `overwrite` is set.

Competitors are collected the way our page is (AI user agent, web fetch view)
but without a browser render: the agent only reads web fetch output, and
rendering a dozen third-party pages per query would cost minutes for nothing.

Dead links leave the field: a result that could not be reached, answered 404/410
or an empty body, or whose search title already says it is an error page is
skipped and the next result takes its place (11/13: one arena held five
"오류안내 페이지", which made our page win by default). A page that blocks AI
agents (Coupang's 403) stays: real agents meet it too and see only the search result.
"""

import hashlib
import re
import shutil
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from agent_adoption.collector import CollectResult, collect_many
from agent_adoption.compete.serp import ENGINE, SearchFn
from agent_adoption.config import CollectConfig, CompeteConfig
from agent_adoption.errors import InvalidUrlError
from agent_adoption.models import Arena, ArenaPage, SearchHit, SearchQuery
from agent_adoption.store import ARENA_FILE, find_queries, save_model
from agent_adoption.urls import snapshot_key, validate_url

PAGES_DIR = "pages"
_SPARE_RESULTS = 10  # asked for beyond `results`: the target, wrappers, bad URLs are skipped
_PAGE_SIZE = 10  # Google's results per page
_FIRST_ERROR_STATUS = 400
_GONE_STATUSES = frozenset({404, 410})
_REDIRECT_PATHS = frozenset({"/goto", "/url"})
_TRACKING_PREFIXES = ("utm_", "nt_", "n_")  # analytics campaigns, Naver ad tags
_ERROR_TITLE = re.compile(
    r"오류\s*안내|not\s*found|\[404\]|요청에\s*실패|페이지를\s*찾을\s*수\s*없", re.IGNORECASE
)
_TRACKING_PARAMS = frozenset(
    {"gclid", "fbclid", "srsltid", "ref", "referrer", "source", "nap", "napm", "_ga", "_gl"}
)

CollectFn = Callable[[Sequence[str], CollectConfig], Awaitable[list[CollectResult]]]


class ArenaExistsError(Exception):
    """The arena is already frozen; rebuilding it would change the field."""


def query_key(query: SearchQuery) -> str:
    """Question and search terms together: changing either is a different arena."""
    text = f"{query.text}\n{query.search_text}"
    return hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()[:10]


def arena_dir(arenas_root: Path, target_url: str, query: SearchQuery) -> Path:
    return arenas_root / snapshot_key(target_url) / query_key(query)


def load_arena(directory: Path) -> Arena:
    return Arena.model_validate_json((directory / ARENA_FILE).read_text(encoding="utf-8"))


def find_arenas(arenas_root: Path, target_url: str) -> list[tuple[Path, Arena]]:
    """Frozen arenas for a target page, in query-key order."""
    root = arenas_root / snapshot_key(target_url)
    if not root.is_dir():
        return []
    found = sorted(child for child in root.iterdir() if (child / ARENA_FILE).is_file())
    return [(directory, load_arena(directory)) for directory in found]


def current_arenas(
    arenas_root: Path, target_url: str, queries_dir: Path
) -> list[tuple[Path, Arena]]:
    """The arenas of the page's current queries. A replaced or dropped query's arena
    stays on disk (it is frozen) but is not measured. Without a query file, all."""
    query_set = find_queries(target_url, queries_dir)
    found = find_arenas(arenas_root, target_url)
    if query_set is None:
        return found
    keys = {query_key(query) for query in query_set.queries}
    return [(directory, arena) for directory, arena in found if directory.name in keys]


def missing_queries(
    arenas_root: Path, target_url: str, queries: Sequence[SearchQuery]
) -> list[SearchQuery]:
    """Queries whose arena has not been frozen yet (e.g. an earlier build failed)."""
    return [
        query
        for query in queries
        if not (arena_dir(arenas_root, target_url, query) / ARENA_FILE).is_file()
    ]


async def build_arena(
    target_url: str,
    query: SearchQuery,
    arenas_root: Path,
    *,
    search: SearchFn,
    config: CompeteConfig,
    collect: CollectFn = collect_many,
    collect_config: CollectConfig | None = None,
    overwrite: bool = False,
) -> tuple[Path, Arena]:
    """Search, pick competitors, collect them, save arena.json. Raises SearchError."""
    directory = arena_dir(arenas_root, target_url, query)
    if (directory / ARENA_FILE).exists() and not overwrite:
        raise ArenaExistsError(f"이미 고정된 검색 결과가 있습니다: {directory}")
    searched_at = datetime.now(UTC)
    pages_root = directory / PAGES_DIR
    if pages_root.exists():
        shutil.rmtree(pages_root)
    base = collect_config or CollectConfig()
    pages_config = replace(base, out_dir=pages_root, skip_render=True)
    field = await _fill_field(
        query.search_text, target_url, search, config, collect, pages_config, collect_config
    )
    arena = Arena(
        target_url=target_url,
        query=query.text,
        search_terms=query.search_terms,
        engine=ENGINE,
        searched_at=searched_at,
        competitors=tuple(_arena_page(hit, result, directory) for hit, result in field.kept),
        skipped=field.skipped,
    )
    save_model(directory, ARENA_FILE, arena)
    return directory, arena


@dataclass(frozen=True)
class _Field:
    kept: tuple[tuple[SearchHit, CollectResult], ...] = ()
    rejected: tuple[str, ...] = ()  # results that cannot compete
    skipped: tuple[str, ...] = ()  # rejected plus invalid URLs, in the arena file


async def _fill_field(
    terms: str,
    target_url: str,
    search: SearchFn,
    config: CompeteConfig,
    collect: CollectFn,
    pages_config: CollectConfig,
    collect_config: CollectConfig | None,
) -> _Field:
    """Result pages until `results` competitors are collected, an empty page, or
    `max_search_pages`."""
    hits: list[SearchHit] = []
    field = _Field()
    tried: set[str] = set()
    for page in range(config.max_search_pages):
        found = await search(terms, config.results + _SPARE_RESULTS, page * _PAGE_SIZE)
        known = {hit.url for hit in hits}
        hits.extend(hit for hit in found if hit.url not in known)
        candidates, _ = pick_competitors(hits, target_url, len(hits), collect_config)
        fresh = [hit for hit in candidates if hit.url not in tried]
        tried.update(hit.url for hit in fresh)
        field = await _collect_until_full(fresh, field, config.results, collect, pages_config)
        if not found or len(field.kept) >= config.results:
            break
    _, invalid = pick_competitors(hits, target_url, len(hits), collect_config)
    return replace(field, skipped=tuple(dict.fromkeys([*field.rejected, *invalid])))


async def _collect_until_full(
    candidates: Sequence[SearchHit],
    field: _Field,
    limit: int,
    collect: CollectFn,
    pages_config: CollectConfig,
) -> _Field:
    """Collect candidates in order, a batch of the missing count at a time."""
    queue = list(candidates)
    while queue and len(field.kept) < limit:
        size = limit - len(field.kept)
        batch, queue = queue[:size], queue[size:]
        named_errors = tuple(hit.url for hit in batch if looks_like_error_page(hit))
        to_fetch = [hit for hit in batch if hit.url not in named_errors]
        results = await collect([hit.url for hit in to_fetch], pages_config) if to_fetch else []
        pairs = list(zip(to_fetch, results, strict=True))
        failed = [(hit, result) for hit, result in pairs if not can_compete(result)]
        for _, result in failed:
            _discard(result, pages_config.out_dir)
        field = _Field(
            kept=(*field.kept, *((hit, result) for hit, result in pairs if can_compete(result))),
            rejected=(*field.rejected, *named_errors, *(hit.url for hit, _ in failed)),
        )
    return field


def looks_like_error_page(hit: SearchHit) -> bool:
    """The search engine indexed an error page ("오류안내 페이지", "[404] Not Found")."""
    return _ERROR_TITLE.search(hit.title) is not None


def can_compete(result: CollectResult) -> bool:
    """Not a dead link: reached, not gone, and a successful answer has a body.
    Blocked answers (403, challenge pages) compete: the page exists for people."""
    if result.page is None:
        return False
    raw = result.page.snapshot.raw
    if raw.status_code is None or raw.status_code in _GONE_STATUSES:
        return False
    return raw.status_code >= _FIRST_ERROR_STATUS or raw.body_bytes > 0


def _discard(result: CollectResult, pages_root: Path | None) -> None:
    """Remove a rejected page's files so the arena keeps only its competitors."""
    if result.page is None or pages_root is None:
        return
    page_dir = result.page.directory.parent  # <pages>/<page key>/<timestamp>
    if page_dir.parent == pages_root:
        shutil.rmtree(page_dir, ignore_errors=True)


def pick_competitors(
    hits: Sequence[SearchHit],
    target_url: str,
    limit: int,
    collect_config: CollectConfig | None = None,
) -> tuple[list[SearchHit], tuple[str, ...]]:
    """The first `limit` valid results that are not the target page, and the skipped URLs."""
    allow_private = collect_config.allow_private if collect_config else False
    target = _page_identity(target_url)
    chosen: list[SearchHit] = []
    seen: set[tuple[str, str, str]] = set()
    skipped: list[str] = []
    for hit in sorted(hits, key=lambda hit: hit.position):
        if len(chosen) == limit:
            break
        try:
            identity = _page_identity(validate_url(hit.url, allow_private=allow_private))
        except InvalidUrlError:
            skipped.append(hit.url)
            continue
        if identity == target or identity in seen or is_redirect_wrapper(hit.url):
            skipped.append(hit.url)
            continue
        seen.add(identity)
        chosen.append(hit)
    return chosen, tuple(skipped)


def is_redirect_wrapper(url: str) -> bool:
    """A link that only forwards elsewhere: Google's /goto and /url, or any URL whose
    query carries another http(s) URL (coupon and tracking links, `opener_url=...`).

    The week 3 pilot got 6 of 8 results as Google /goto links and 4 of 5 as shop
    coupon links; collecting them yields redirect stubs, not competing pages.
    """
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host.startswith(("google.", "www.google.")) and parts.path in _REDIRECT_PATHS:
        return True
    values = (value.strip().lower() for _, value in parse_qsl(parts.query))
    return any(value.startswith(("http://", "https://")) for value in values)


def _page_identity(url: str) -> tuple[str, str, str]:
    """Host, path and the non-tracking query: the same product page with other
    tracking parameters is the same, but `goodsDetail?goodsNo=1` and `=2` differ."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    query = sorted(
        (name, value) for name, value in parse_qsl(parts.query) if not _is_tracking(name.lower())
    )
    return host, parts.path.rstrip("/") or "/", urlencode(query)


def _is_tracking(name: str) -> bool:
    return name.startswith(_TRACKING_PREFIXES) or name in _TRACKING_PARAMS


def _arena_page(hit: SearchHit, result: CollectResult, directory: Path) -> ArenaPage:
    if result.page is None:
        return ArenaPage(hit=hit, error=result.error or "수집 실패")
    relative = result.page.directory.relative_to(directory).as_posix()
    return ArenaPage(hit=hit, snapshot_dir=relative)
