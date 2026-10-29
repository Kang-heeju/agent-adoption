"""Competition setup (week 3): search queries and frozen search results ("arenas").

The competitors are not chosen by people: whatever a real search engine shows
for a shopper's query is the field. Results and their pages are frozen at
collection time, so before/after comparisons run against exactly the same field.
"""

from datetime import datetime

from pydantic import Field

from agent_adoption.models.base import FrozenModel
from agent_adoption.models.measurement import LlmUsage


class SearchQuery(FrozenModel):
    """A shopper's question and the keywords an agent would search for it.

    Agents do not paste the question into a search engine; they search keywords
    ("두유 24팩 2만원") and answer the question ("2만원대 두유 24개입 추천해줘").
    A conversational question sent as-is returned off-topic results in the week 3
    pilot (Google latched onto "이하").
    """

    text: str = Field(min_length=1, max_length=200)  # what the shopper asks the agent
    search_terms: str | None = Field(default=None, max_length=200)  # None: search `text`
    rationale: str | None = None  # which facts the query was built from
    reviewed: bool = False  # checked by a person (질의 검수)

    @property
    def search_text(self) -> str:
        return self.search_terms or self.text


class QuerySet(FrozenModel):
    url: str
    queries: tuple[SearchQuery, ...] = ()
    generator_model: str | None = None  # None: written by a person
    usage: LlmUsage | None = None


class SearchHit(FrozenModel):
    """One organic search result as the engine listed it."""

    position: int = Field(ge=1)
    title: str
    url: str
    snippet: str = ""


class ArenaPage(FrozenModel):
    """A competitor: its search listing and its frozen snapshot."""

    hit: SearchHit
    snapshot_dir: str | None = None  # relative to the arena directory; None: not collected
    error: str | None = None  # why it was not collected


class Arena(FrozenModel):
    """Search results for one query, frozen with each page's snapshot."""

    target_url: str
    query: str  # the shopper's question the agent answers
    search_terms: str | None = None  # what was searched; None: the question itself
    engine: str
    searched_at: datetime
    competitors: tuple[ArenaPage, ...] = ()
    skipped: tuple[str, ...] = ()  # result URLs left out (the target itself, invalid URLs)
