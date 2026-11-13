"""Tunable settings. Every config is frozen: build a new instance to change a value."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType

from agent_adoption.models import ExtractionMode


@dataclass(frozen=True)
class AgentProfile:
    name: str
    user_agent: str


# Published user-agent strings of user-triggered AI fetchers (the agent reading a
# page because a person asked it something). "browser" is for comparison: if the
# browser profile gets through but an AI profile is refused, the site blocks AI.
AGENT_PROFILES: Mapping[str, AgentProfile] = MappingProxyType(
    {
        "chatgpt-user": AgentProfile(
            "chatgpt-user",
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; "
            "ChatGPT-User/1.0; +https://openai.com/bot",
        ),
        "claude-user": AgentProfile(
            "claude-user",
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; "
            "Claude-User/1.0; +Claude-User@anthropic.com)",
        ),
        "browser": AgentProfile(
            "browser",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36",
        ),
    }
)
DEFAULT_PROFILE = "chatgpt-user"


def get_profile(name: str) -> AgentProfile:
    try:
        return AGENT_PROFILES[name]
    except KeyError:
        available = ", ".join(sorted(AGENT_PROFILES))
        raise ValueError(f"알 수 없는 프로필 '{name}'. 사용 가능: {available}") from None


def _require_positive(**values: float) -> None:
    for name, value in values.items():
        if value <= 0:
            raise ValueError(f"{name}은(는) 0보다 커야 합니다: {value}")


@dataclass(frozen=True)
class FetchConfig:
    """Raw HTTP GET as an AI agent does it (no JavaScript)."""

    profile: str = DEFAULT_PROFILE
    timeout_s: float = 20.0
    max_bytes: int = 10 * 1024 * 1024
    max_redirects: int = 5

    def __post_init__(self) -> None:
        get_profile(self.profile)
        _require_positive(timeout_s=self.timeout_s, max_bytes=self.max_bytes)
        if self.max_redirects < 0:
            raise ValueError("max_redirects는 0 이상이어야 합니다.")

    @property
    def user_agent(self) -> str:
        return get_profile(self.profile).user_agent


@dataclass(frozen=True)
class RenderConfig:
    """Real browser render, used for diagnosis and ground truth (what humans see).

    The page is scrolled to the bottom step by step before capture so that
    lazy-loaded detail sections (common on Korean product pages) actually load.
    At the bottom it waits up to `bottom_wait_ms` for the page to grow (a slow
    "load more" request) before deciding it is done.
    `timeout_s` bounds the whole render: navigation, scrolling and capture.
    Screenshots are capped at `max_screenshot_height` px to keep files manageable.
    """

    user_agent: str = AGENT_PROFILES["browser"].user_agent
    viewport_width: int = 1280
    viewport_height: int = 900
    timeout_s: float = 90.0
    scroll_step_px: int = 800
    scroll_pause_ms: int = 200
    bottom_wait_ms: int = 1500
    max_scroll_steps: int = 60
    settle_ms: int = 1000
    screenshot_quality: int = 70
    max_screenshot_height: int = 20_000

    def __post_init__(self) -> None:
        _require_positive(
            viewport_width=self.viewport_width,
            viewport_height=self.viewport_height,
            timeout_s=self.timeout_s,
            scroll_step_px=self.scroll_step_px,
            max_screenshot_height=self.max_screenshot_height,
        )
        waits = (self.max_scroll_steps, self.settle_ms, self.scroll_pause_ms, self.bottom_wait_ms)
        if min(waits) < 0:
            names = "max_scroll_steps, settle_ms, scroll_pause_ms, bottom_wait_ms"
            raise ValueError(f"{names}는 0 이상이어야 합니다.")
        if not 1 <= self.screenshot_quality <= 100:
            raise ValueError("screenshot_quality는 1에서 100 사이여야 합니다.")


@dataclass(frozen=True)
class WebFetchConfig:
    """How fetched HTML becomes the markdown an agent reads.

    Default FULL (week 2): on the dev samples, main-content extraction dropped 6 of
    the 21 facts readable without JavaScript (prices and spec tables sit outside the
    "article" it looks for), while full conversion kept all 21 even at 10,000 chars.
    `max_chars` is a fixed character budget, not tokens, so results stay
    model-independent. `min_main_chars` only applies to MAIN_CONTENT: shorter
    extractions fall back to FULL. Re-run scripts/compare_webfetch.py to revisit.
    """

    mode: ExtractionMode = ExtractionMode.FULL
    max_chars: int = 30_000
    min_main_chars: int = 200

    def __post_init__(self) -> None:
        _require_positive(max_chars=self.max_chars)
        if self.min_main_chars < 0:
            raise ValueError("min_main_chars는 0 이상이어야 합니다.")


@dataclass(frozen=True)
class CollectConfig:
    fetch: FetchConfig = field(default_factory=FetchConfig)
    render: RenderConfig = field(default_factory=RenderConfig)
    webfetch: WebFetchConfig = field(default_factory=WebFetchConfig)
    out_dir: Path = Path("data/snapshots")
    allow_private: bool = False
    skip_render: bool = False


@dataclass(frozen=True)
class MeasureConfig:
    """Language-model measurements (week 2): ground truth and comprehension accuracy.

    Ground truth is extracted once per page by a strong model from what humans see
    (rendered text + screenshot tiles) and then reviewed by a person. Answers come
    from a cheaper model that sees only the web fetch output, as an agent would.
    """

    truth_model: str = "claude-opus-5-5"
    answer_model: str = "claude-haiku-5-5"
    tile_height: int = 1500  # px; under the ~1568px edge where models downscale images
    max_tiles: int = 14  # covers the 20,000px screenshot cap
    max_truth_text_chars: int = 60_000
    truth_max_tokens: int = 4096
    answer_max_tokens: int = 2048
    trials: int = 1  # answering runs per page; accuracy averages over all of them

    def __post_init__(self) -> None:
        _require_positive(
            tile_height=self.tile_height,
            max_tiles=self.max_tiles,
            max_truth_text_chars=self.max_truth_text_chars,
            truth_max_tokens=self.truth_max_tokens,
            answer_max_tokens=self.answer_max_tokens,
            trials=self.trials,
        )


@dataclass(frozen=True)
class CompeteConfig:
    """Competition against real search results (week 3).

    Queries come from the ground truth (category, price range, key specs) via a
    mid-tier model. The search keeps `results` competitors, our page is slotted in
    at a position that rotates with the trial number, and a cheap model plays the
    shopping agent: it reads the result list, opens up to `max_fetches` pages
    through a fetch tool (their frozen web fetch output), and recommends one link.
    """

    query_model: str = "claude-sonnet-5-5"
    queries_per_page: int = 1
    query_max_tokens: int = 1024
    results: int = 5  # competitors per query; the list shows results + 1 with our page
    # Google returns ~10 results a page, many of them redirect wrappers: a second
    # page is fetched (one more SerpApi search) when the first leaves too few.
    max_search_pages: int = 2
    agent_model: str = "claude-haiku-5-5"
    max_fetches: int = 3
    agent_max_tokens: int = 4096  # Haiku 5.5 writes longer reasons than 4.5 (11/13)
    trials: int = 1
    snippet_chars: int = 160  # our page's summary when it has no meta description

    def __post_init__(self) -> None:
        _require_positive(
            queries_per_page=self.queries_per_page,
            query_max_tokens=self.query_max_tokens,
            results=self.results,
            max_search_pages=self.max_search_pages,
            agent_max_tokens=self.agent_max_tokens,
            trials=self.trials,
            snippet_chars=self.snippet_chars,
        )
        if self.max_fetches < 0:
            raise ValueError("max_fetches는 0 이상이어야 합니다.")


@dataclass(frozen=True)
class ImproveConfig:
    """Improvements (week 4): the LLM-written summary uses a mid-tier model."""

    summary_model: str = "claude-sonnet-5-5"
    summary_max_tokens: int = 1024

    def __post_init__(self) -> None:
        _require_positive(summary_max_tokens=self.summary_max_tokens)
