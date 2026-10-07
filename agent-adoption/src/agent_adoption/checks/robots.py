"""Which AI bots a site's robots.txt keeps away from a page.

Bots are grouped by why they visit. Blocking training crawlers is a legitimate
content policy; blocking search indexers or user-triggered fetchers keeps the
page out of AI answers, which is what this project measures.
Tokens follow the operators' published documentation (OpenAI, Anthropic,
Perplexity, Google, Common Crawl).
"""

from dataclasses import dataclass
from enum import StrEnum

from protego import Protego


class BotPurpose(StrEnum):
    USER = "user"  # fetches a page because a person asked the assistant
    SEARCH = "search"  # indexes pages for the assistant's search results
    TRAINING = "training"  # collects data for model training


@dataclass(frozen=True)
class AiBot:
    token: str
    purpose: BotPurpose


AI_BOTS = (
    AiBot("ChatGPT-User", BotPurpose.USER),
    AiBot("OAI-SearchBot", BotPurpose.SEARCH),
    AiBot("GPTBot", BotPurpose.TRAINING),
    AiBot("Claude-User", BotPurpose.USER),
    AiBot("Claude-SearchBot", BotPurpose.SEARCH),
    AiBot("ClaudeBot", BotPurpose.TRAINING),
    AiBot("Perplexity-User", BotPurpose.USER),
    AiBot("PerplexityBot", BotPurpose.SEARCH),
    AiBot("Google-Extended", BotPurpose.TRAINING),
    AiBot("CCBot", BotPurpose.TRAINING),
)


def blocked_ai_bots(robots_txt: str, page_url: str) -> tuple[AiBot, ...]:
    """AI bots that `robots_txt` disallows from fetching `page_url`, in AI_BOTS order."""
    parser = Protego.parse(robots_txt)
    return tuple(bot for bot in AI_BOTS if not parser.can_fetch(page_url, bot.token))
