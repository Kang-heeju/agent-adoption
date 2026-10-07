"""What we collect for one URL at one point in time (week 1).

File fields hold paths relative to the snapshot directory, so a snapshot
directory can be moved or archived as a unit.
"""

from datetime import datetime
from enum import StrEnum

from pydantic import Field

from agent_adoption.models.base import SCHEMA_VERSION, FrozenModel


class ExtractionMode(StrEnum):
    """How the web fetch view turns HTML into markdown."""

    MAIN_CONTENT = "main_content"  # readability-style main text extraction
    FULL = "full"  # whole page minus scripts/styles


class RawFetchResult(FrozenModel):
    """Original HTML exactly as an AI agent's HTTP GET receives it (no JavaScript)."""

    requested_url: str
    final_url: str | None = None
    profile: str
    user_agent: str
    status_code: int | None = None
    content_type: str | None = None
    encoding: str | None = None  # charset used to decode; raw.html is always saved as UTF-8
    elapsed_ms: int | None = Field(default=None, ge=0)
    body_bytes: int = Field(default=0, ge=0)
    blocked: bool = False
    block_reason: str | None = None
    error: str | None = None
    html_file: str | None = None


class RenderResult(FrozenModel):
    """Page as a human sees it in a browser. Used for diagnosis and ground truth only."""

    final_url: str | None = None
    title: str | None = None
    status_code: int | None = None
    text_chars: int = Field(default=0, ge=0)
    # False: the scroll limit stopped first, so lazy sections further down may be missing.
    scrolled_to_bottom: bool | None = None
    html_file: str | None = None
    text_file: str | None = None
    screenshot_file: str | None = None
    error: str | None = None


class WebFetchView(FrozenModel):
    """Markdown the agent would read: main content -> markdown -> length limit.

    It is converted from whatever the agent received, even a block or error page,
    so check `PageSnapshot.has_agent_view` before using it as measurement input.
    """

    mode: ExtractionMode
    used_mode: ExtractionMode
    original_chars: int = Field(ge=0)
    output_chars: int = Field(ge=0)
    truncated: bool
    max_chars: int = Field(gt=0)
    markdown_file: str | None = None
    error: str | None = None


class SiteFile(FrozenModel):
    """A file at the site root that agents consult (robots.txt, llms.txt).

    Fetched with the same AI profile as the page. A 404 is not an error: it just
    means the site has no such file.
    """

    url: str
    status_code: int | None = None
    content_type: str | None = None
    found: bool = False  # 200 with a text body, not an HTML page served in its place
    file: str | None = None  # saved copy, relative to the snapshot directory
    # Over MAX_SITE_FILE_BYTES: only the complete lines before the cut were kept.
    truncated: bool = False
    error: str | None = None


class PageSnapshot(FrozenModel):
    schema_version: str = SCHEMA_VERSION
    snapshot_id: str
    url: str
    collected_at: datetime
    raw: RawFetchResult
    rendered: RenderResult | None = None
    webfetch: WebFetchView | None = None
    robots_txt: SiteFile | None = None  # None: not collected (snapshots before week 2)
    llms_txt: SiteFile | None = None

    @property
    def has_agent_view(self) -> bool:
        """Whether `webfetch.md` is the product page as the agent received it.

        False for blocked responses, HTTP errors, cut-off or failed downloads and failed
        conversions. Their files are kept for diagnosis but are not measurement input.
        """
        return (
            not self.raw.blocked
            and self.raw.error is None
            and self.webfetch is not None
            and self.webfetch.error is None
        )
