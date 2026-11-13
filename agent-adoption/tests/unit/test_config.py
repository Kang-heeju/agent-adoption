import pytest

from agent_adoption.config import (
    AGENT_PROFILES,
    DEFAULT_PROFILE,
    CollectConfig,
    CompeteConfig,
    FetchConfig,
    MeasureConfig,
    RenderConfig,
    get_profile,
)


def test_default_profile_is_a_user_triggered_ai_fetcher() -> None:
    assert DEFAULT_PROFILE in AGENT_PROFILES
    assert "ChatGPT-User" in FetchConfig().user_agent


def test_get_profile_lists_available_names_on_error() -> None:
    with pytest.raises(ValueError, match="chatgpt-user"):
        get_profile("unknown")


@pytest.mark.parametrize(
    "kwargs",
    [{"timeout_s": 0}, {"max_bytes": 0}, {"max_redirects": -1}],
)
def test_fetch_config_rejects_invalid_values(kwargs: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        FetchConfig(**kwargs)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"viewport_width": 0},
        {"timeout_s": -1},
        {"scroll_step_px": 0},
        {"max_scroll_steps": -1},
        {"settle_ms": -1},
        {"scroll_pause_ms": -1},
        {"bottom_wait_ms": -1},
        {"screenshot_quality": 0},
        {"screenshot_quality": 101},
        {"max_screenshot_height": 0},
    ],
)
def test_render_config_rejects_invalid_values(kwargs: dict[str, int]) -> None:
    with pytest.raises(ValueError):
        RenderConfig(**kwargs)  # type: ignore[arg-type]


def test_configs_are_immutable() -> None:
    config = CollectConfig()
    with pytest.raises(AttributeError):
        config.skip_render = True  # type: ignore[misc]


def test_main_experiment_uses_haiku_5_5_as_the_cheap_model() -> None:
    # 11/13 decision: the cheap tier for the main experiment is the current Haiku.
    assert MeasureConfig().answer_model == "claude-haiku-5-5"
    assert CompeteConfig().agent_model == "claude-haiku-5-5"


def test_agent_answers_have_room_for_haiku_5_5() -> None:
    # 11/13: with 1024 output tokens, 19 of 60 adoption runs on 11번가 were cut off
    assert CompeteConfig().agent_max_tokens >= 4096
