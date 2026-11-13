from pathlib import Path

import pytest

from agent_adoption.compete.arena import (
    ArenaExistsError,
    arena_dir,
    build_arena,
    current_arenas,
    find_arenas,
    is_redirect_wrapper,
    load_arena,
    missing_queries,
    pick_competitors,
)
from agent_adoption.compete.listings import competitor_listings
from agent_adoption.config import CompeteConfig
from agent_adoption.models import QuerySet, SearchQuery
from agent_adoption.store import save_model, truth_path

from ..pages import URL, PageBuilder
from .helpers import (
    BLOCKED_URL,
    EMPTY_URL,
    FAILING_URL,
    NOT_FOUND_URL,
    FakeCollect,
    FakeSearch,
    hit,
)

QUERY = SearchQuery(text="두유 추천해줘", search_terms="두유 추천")
OTHER = SearchQuery(text="q")
HITS = (
    hit(3, "https://c.example.com/item/3"),
    hit(1, "https://m.shop.example.com/p/1?utm_source=google"),  # the target itself
    hit(2, "https://a.example.com/item/1"),
    hit(4, "https://a.example.com/item/1/"),  # same page again
    hit(5, "ftp://files.example.com/x"),
    hit(6, "http://127.0.0.1/admin"),
    hit(7, BLOCKED_URL),
    hit(8, FAILING_URL),
    hit(9, "https://late.example.com/p"),
)
WRAPPERS = (
    "https://www.google.co.kr/goto?url=CAESZgHr",
    "https://google.com/url?q=x",
    "https://m.shop.example.com/exec/front/newcoupon/IssueDownload?opener_url=https%3A%2F%2Fa.com",
)


def test_pick_competitors_skips_the_target_duplicates_and_unsafe_urls() -> None:
    chosen, skipped = pick_competitors(HITS, URL, limit=4)
    assert [hit.position for hit in chosen] == [2, 3, 7, 8]
    assert len(skipped) == 4


def test_redirect_wrappers_are_skipped_but_ordinary_queries_are_not() -> None:
    hits = [hit(n, url) for n, url in enumerate(WRAPPERS, start=1)]
    chosen, skipped = pick_competitors([*hits, hit(9, "https://a.com/p?id=3&ref=google")], URL, 5)
    assert [hit.position for hit in chosen] == [9] and len(skipped) == 3
    assert all(is_redirect_wrapper(url) for url in WRAPPERS)
    assert not is_redirect_wrapper("https://www.google.com/search?q=https")


async def test_build_arena_searches_collects_and_freezes(
    pages: PageBuilder, tmp_path: Path
) -> None:
    search, collect = FakeSearch(HITS[:3]), FakeCollect(pages)
    root = tmp_path / "arenas"
    directory, arena = await build_arena(
        URL, QUERY, root, search=search, config=CompeteConfig(results=2), collect=collect
    )

    assert search.calls == [("두유 추천", 12, 0)]  # results + spare; enough on page 1
    assert directory == arena_dir(root, URL, QUERY)
    assert (arena.query, arena.search_terms) == ("두유 추천해줘", "두유 추천")
    assert arena_dir(root, URL, QUERY.updated(text="다른 질문")) != directory
    assert collect.configs[0].skip_render and collect.configs[0].out_dir == directory / "pages"
    assert [page.hit.position for page in arena.competitors] == [2, 3]
    assert load_arena(directory) == arena
    assert find_arenas(root, URL) == [(directory, arena)]
    assert "39,000원" in competitor_listings(directory, arena)[0].content


async def test_dead_links_are_replaced_by_later_results(pages: PageBuilder, tmp_path: Path) -> None:
    # 11/13: an arena of five "오류안내 페이지" (HTTP 200, empty body) made adoption meaningless
    search = FakeSearch(
        (
            hit(1, FAILING_URL),
            hit(2, EMPTY_URL),
            hit(3, NOT_FOUND_URL),
            hit(4, "https://error.example.com/p", title="오류안내 페이지 - 소소샵"),
            hit(5, "https://gone2.example.com/p", title="[404] Not Found Error"),
            hit(6, "https://ok.example.com/1"),
        ),
        more=(hit(11, "https://ok.example.com/2"), hit(12, "https://ok.example.com/3")),
    )
    collect = FakeCollect(pages)
    directory, arena = await build_arena(
        URL, OTHER, tmp_path, search=search, config=CompeteConfig(results=2), collect=collect
    )

    assert [page.hit.position for page in arena.competitors] == [6, 11]
    assert all(page.snapshot_dir for page in arena.competitors)
    assert {FAILING_URL, EMPTY_URL, NOT_FOUND_URL, "https://error.example.com/p"} <= set(
        arena.skipped
    )
    assert "https://error.example.com/p" not in collect.requested  # an error title is not fetched
    assert len(list((directory / "pages").iterdir())) == 2  # rejected pages are not kept


async def test_a_page_that_blocks_agents_still_competes(pages: PageBuilder, tmp_path: Path) -> None:
    # Shops like Coupang answer AI agents with 403: the agent sees only the search result
    search = FakeSearch((hit(1, BLOCKED_URL), hit(2, "https://ok.example.com/1")))
    directory, arena = await build_arena(
        URL,
        OTHER,
        tmp_path,
        search=search,
        config=CompeteConfig(results=2),
        collect=FakeCollect(pages),
    )
    assert [page.hit.url for page in arena.competitors] == [BLOCKED_URL, "https://ok.example.com/1"]
    listings = competitor_listings(directory, arena)
    assert listings[0].content.startswith("(페이지를 가져오지 못했습니다: 차단 페이지")


async def test_a_frozen_arena_is_not_searched_again_unless_asked(
    pages: PageBuilder, tmp_path: Path
) -> None:
    search, collect = FakeSearch(HITS[:3]), FakeCollect(pages)
    root, config = tmp_path / "arenas", CompeteConfig(results=2)
    await build_arena(URL, OTHER, root, search=search, config=config, collect=collect)
    with pytest.raises(ArenaExistsError):
        await build_arena(URL, OTHER, root, search=search, config=config, collect=collect)
    directory, _ = await build_arena(
        URL, OTHER, root, search=search, config=config, collect=collect, overwrite=True
    )
    assert len(search.calls) == 2
    assert len(list((directory / "pages").iterdir())) == 2  # old pages were replaced


async def test_a_second_result_page_fills_up_the_field(pages: PageBuilder, tmp_path: Path) -> None:
    search = FakeSearch(
        (hit(1, "https://a.example.com/1"), hit(2, "https://www.google.co.kr/goto?url=x")),
        more=(hit(11, "https://b.example.com/2"), hit(12, "https://a.example.com/1")),
    )
    _, arena = await build_arena(
        URL,
        OTHER,
        tmp_path,
        search=search,
        config=CompeteConfig(results=3),
        collect=FakeCollect(pages),
    )
    assert [call[2] for call in search.calls] == [0, 10]  # max_search_pages=2
    assert [page.hit.position for page in arena.competitors] == [1, 11]


async def test_no_results_still_freezes_an_empty_arena(pages: PageBuilder, tmp_path: Path) -> None:
    collect = FakeCollect(pages)
    _, arena = await build_arena(
        URL, OTHER, tmp_path, search=FakeSearch(()), config=CompeteConfig(), collect=collect
    )
    assert arena.competitors == () and collect.configs == []
    assert find_arenas(tmp_path / "nothing", URL) == []


def test_products_told_apart_by_query_parameters_are_different_pages() -> None:
    target = "https://www.e-himart.co.kr/app/goods/goodsDetail?goodsNo=0056166977"
    hits = [
        hit(1, "https://m.e-himart.co.kr/app/goods/goodsDetail?goodsNo=0056166977&utm_source=g"),
        hit(2, "https://www.e-himart.co.kr/app/goods/goodsDetail?goodsNo=0011111111"),
        hit(3, "https://www.e-himart.co.kr/app/goods/goodsDetail?gclid=x&goodsNo=0011111111"),
        hit(4, "https://www.e-himart.co.kr/app/goods/goodsDetail?goodsNo=0022222222"),
    ]
    chosen, skipped = pick_competitors(hits, target, limit=5)
    assert [hit.position for hit in chosen] == [2, 4]  # 1 is the target, 3 a repeat of 2
    assert len(skipped) == 2


async def test_only_the_current_queries_arenas_are_measured_or_missing(
    pages: PageBuilder, tmp_path: Path
) -> None:
    root, queries_dir = tmp_path / "arenas", tmp_path / "queries"
    for query in (QUERY, OTHER):
        search, collect = FakeSearch(HITS), FakeCollect(pages)
        await build_arena(URL, query, root, search=search, config=CompeteConfig(), collect=collect)
    assert len(current_arenas(root, URL, queries_dir)) == 2  # no query file yet: all
    replaced = QUERY.updated(text="두유 대용량 추천해줘")
    query_set = QuerySet(url=URL, queries=(OTHER, replaced))
    path = truth_path(queries_dir, URL)
    save_model(path.parent, path.name, query_set)
    assert [arena.query for _, arena in current_arenas(root, URL, queries_dir)] == ["q"]
    assert missing_queries(root, URL, query_set.queries) == [replaced]
