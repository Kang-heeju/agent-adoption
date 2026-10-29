"""Search result entries as the shopping agent sees them, and what fetching them returns.

A competitor's listing is the search engine's own title and snippet; our page's
is built the way a search engine would (title + meta description, else the first
words of the page). Fetching returns the frozen web fetch markdown, or the
failure an agent would get (blocked, error page), never the rendered page.
"""

from dataclasses import dataclass
from pathlib import Path

from agent_adoption.checks.html_signals import meta_description, page_title
from agent_adoption.matching import markdown_to_text
from agent_adoption.models import Arena, PageSnapshot
from agent_adoption.store import artifact_file, load_snapshot

NOT_COLLECTED = "(페이지를 가져오지 못했습니다)"


@dataclass(frozen=True)
class Listing:
    url: str
    title: str
    snippet: str
    content: str  # what the fetch tool returns for this result
    is_target: bool = False


def target_listing(directory: Path, snapshot: PageSnapshot, snippet_chars: int) -> Listing:
    raw_html = _read(directory, snapshot.raw.html_file) or ""
    markdown = agent_markdown(directory, snapshot)
    title = page_title(raw_html) if raw_html else None
    rendered_title = snapshot.rendered.title if snapshot.rendered else None
    snippet = meta_description(raw_html) if raw_html else None
    if not snippet and markdown:
        snippet = " ".join(markdown_to_text(markdown).split())[:snippet_chars]
    return Listing(
        url=snapshot.url,
        title=title or rendered_title or snapshot.url,
        snippet=snippet or "",
        content=markdown if markdown is not None else fetch_failure(snapshot),
        is_target=True,
    )


def competitor_listings(directory: Path, arena: Arena) -> list[Listing]:
    listings = []
    for page in arena.competitors:
        content = NOT_COLLECTED
        if page.snapshot_dir is not None:
            snapshot_directory = directory / page.snapshot_dir
            snapshot = load_snapshot(snapshot_directory)
            markdown = agent_markdown(snapshot_directory, snapshot)
            content = markdown if markdown is not None else fetch_failure(snapshot)
        listings.append(
            Listing(
                url=page.hit.url, title=page.hit.title, snippet=page.hit.snippet, content=content
            )
        )
    return listings


def agent_markdown(directory: Path, snapshot: PageSnapshot) -> str | None:
    """webfetch.md when it is the page the agent received, else None."""
    if not snapshot.has_agent_view or snapshot.webfetch is None:
        return None
    return _read(directory, snapshot.webfetch.markdown_file)


def fetch_failure(snapshot: PageSnapshot) -> str:
    raw = snapshot.raw
    reason = raw.block_reason if raw.blocked else raw.error
    if reason is None and snapshot.webfetch is not None:
        reason = snapshot.webfetch.error
    return f"(페이지를 가져오지 못했습니다: {reason or '알 수 없는 오류'})"


def _read(directory: Path, name: str | None) -> str | None:
    path = artifact_file(directory, name)
    return path.read_text(encoding="utf-8") if path is not None and path.is_file() else None
