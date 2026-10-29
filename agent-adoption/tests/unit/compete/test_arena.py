from pathlib import Path

import pytest

from agent_adoption.compete.arena import (
    ArenaExistsError,
    arena_dir,
    build_arena,
    find_arenas,
    is_redirect_wrapper,
    load_arena,
    pick_competitors,
)
from agent_adoption.compete.listings import competitor_listings
from agent_adoption.config import CompeteConfig
from agent_adoption.models import SearchQuery

from ..pages import URL, PageBuilder
from .helpers import BLOCKED_URL, FAILING_URL, FakeCollect, FakeSearch, hit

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
    search, collect = FakeSearch(HITS), FakeCollect(pages)
    root = tmp_path / "arenas"
    directory, arena = await build_arena(
        URL, QUERY, root, search=search, config=CompeteConfig(results=4), collect=collect
    )

    assert search.calls == [("두유 추천", 14, 0)]  # results + spare; enough on page 1
    assert directory == arena_dir(root, URL, QUERY)
    assert (arena.query, arena.search_terms) == ("두유 추천해줘", "두유 추천")
    assert arena_dir(root, URL, QUERY.updated(text="다른 질문")) != directory
    assert collect.configs[0].skip_render and collect.configs[0].out_dir == directory / "pages"
    assert [page.hit.position for page in arena.competitors] == [2, 3, 7, 8]
    assert arena.competitors[3].snapshot_dir is None and arena.competitors[3].error
    assert load_arena(directory) == arena
    assert find_arenas(root, URL) == [(directory, arena)]

    listings = competitor_listings(directory, arena)
    assert "39,000원" in listings[0].content
    assert listings[2].content.startswith("(페이지를 가져오지 못했습니다: 차단 페이지")
    assert listings[3].content == "(페이지를 가져오지 못했습니다)"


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
