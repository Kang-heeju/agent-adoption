from agent_adoption.checks.robots import AI_BOTS, BotPurpose, blocked_ai_bots

PAGE = "https://shop.example.com/goods/1?no=3"


def tokens(robots_txt: str, page: str = PAGE) -> set[str]:
    return {bot.token for bot in blocked_ai_bots(robots_txt, page)}


def test_every_bot_purpose_is_covered() -> None:
    assert {bot.purpose for bot in AI_BOTS} == set(BotPurpose)


def test_empty_robots_txt_blocks_nobody() -> None:
    assert tokens("") == set()


def test_named_group_blocks_only_that_bot() -> None:
    assert tokens("User-agent: GPTBot\nDisallow: /\n") == {"GPTBot"}


def test_star_group_blocks_every_bot_without_its_own_group() -> None:
    robots = "User-agent: *\nDisallow: /goods/\n\nUser-agent: ChatGPT-User\nAllow: /\n"
    blocked = tokens(robots)
    assert "ChatGPT-User" not in blocked
    assert {"ClaudeBot", "Claude-User", "PerplexityBot"} <= blocked


def test_wildcard_paths_are_understood() -> None:
    robots = "User-agent: *\nDisallow: /*?no=\n"
    assert "ClaudeBot" in tokens(robots)
    assert tokens(robots, "https://shop.example.com/goods/1") == set()


def test_rules_for_other_paths_do_not_apply() -> None:
    assert tokens("User-agent: *\nDisallow: /cart/\n") == set()
