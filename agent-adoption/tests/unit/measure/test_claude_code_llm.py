from collections.abc import AsyncIterable, AsyncIterator
from typing import Any

import pytest
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    CLINotFoundError,
    ProcessError,
    ResultMessage,
    TextBlock,
)

from agent_adoption.measure.claude_code_llm import ClaudeCodeLlm
from agent_adoption.measure.llm import ImagePart, LlmError, LlmRequest, TextPart

SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}
REQUEST = LlmRequest(
    model="claude-haiku-4-5-20251001",
    system="페이지 내용만 보고 답하세요.",
    parts=(TextPart("질문: 가격은? /help @README.md"), ImagePart(b"\xff\xd8jpeg")),
    schema=SCHEMA,
    max_tokens=512,
)
MODEL_USAGE: dict[str, Any] = {
    "claude-haiku-4-5-20251001": {
        "inputTokens": 900,
        "cacheReadInputTokens": 60,
        "cacheCreationInputTokens": 40,
        "outputTokens": 200,
    }
}


def result(
    structured: Any = None,
    *,
    subtype: str = "success",
    is_error: bool = False,
    errors: list[str] | None = None,
    model_usage: dict[str, Any] | None = MODEL_USAGE,
) -> ResultMessage:
    return ResultMessage(
        subtype=subtype,
        duration_ms=10,
        duration_api_ms=8,
        is_error=is_error,
        num_turns=2,
        session_id="s1",
        structured_output=structured,
        model_usage=model_usage,  # type: ignore[arg-type]
        errors=errors,
    )


class FakeQuery:
    """Stands in for `claude_agent_sdk.query`, recording what it was given."""

    def __init__(self, *messages: Any, raises: Exception | None = None) -> None:
        self.messages = messages
        self.raises = raises
        self.options: ClaudeAgentOptions | None = None
        self.prompt: list[dict[str, Any]] = []

    async def __call__(
        self, *, prompt: AsyncIterable[dict[str, Any]], options: ClaudeAgentOptions
    ) -> AsyncIterator[Any]:
        self.options = options
        self.prompt = [message async for message in prompt]
        if self.raises is not None:
            raise self.raises
        for message in self.messages:
            yield message


async def test_runs_one_tool_free_structured_call_on_the_claude_code_login() -> None:
    fake = FakeQuery(
        AssistantMessage(content=[TextBlock("...")], model="claude-haiku-4-5-20251001"),
        result({"answer": "16,990원"}),
    )

    reply = await ClaudeCodeLlm(fake).complete_json(REQUEST)

    assert reply.data == {"answer": "16,990원"}
    assert reply.usage.input_tokens == 1_000  # cache reads and writes are input too
    assert reply.usage.output_tokens == 200
    assert reply.usage.cost_usd == pytest.approx(1_000 * 1 / 1e6 + 200 * 5 / 1e6)
    options = fake.options
    assert options is not None
    assert options.model == "claude-haiku-4-5-20251001"
    assert options.system_prompt == "페이지 내용만 보고 답하세요."
    assert options.output_format == {"type": "json_schema", "schema": SCHEMA}
    assert options.tools == []
    assert options.mcp_servers == {} and options.strict_mcp_config
    assert options.setting_sources == []  # no CLAUDE.md, hooks, or plugins from this machine
    assert options.verbatim_prompts  # page text like "/help" or "@file" stays plain text
    assert options.thinking == {"type": "disabled"}
    assert options.env["ANTHROPIC_API_KEY"] == ""  # bill the subscription, never the API
    assert options.env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "512"


async def test_sends_text_and_jpeg_parts_as_one_user_message() -> None:
    fake = FakeQuery(result({"answer": "x"}))

    await ClaudeCodeLlm(fake).complete_json(REQUEST)

    assert len(fake.prompt) == 1
    message = fake.prompt[0]
    assert message["type"] == "user"
    content = message["message"]["content"]
    assert content[0] == {"type": "text", "text": "질문: 가격은? /help @README.md"}
    assert content[1]["type"] == "image"
    assert content[1]["source"]["media_type"] == "image/jpeg"


@pytest.mark.parametrize(
    ("messages", "expected"),
    [
        ((), "결과를 받지 못했습니다"),
        ((result(None, subtype="error_max_turns", is_error=True, errors=["max turns"]),), "max"),
        ((result(None, is_error=True, errors=["rate limited"]),), "rate limited"),
        ((result(None),), "JSON 객체"),
        ((result(["not", "an", "object"]),), "JSON 객체"),
    ],
)
async def test_unusable_runs_raise_llm_error(messages: tuple[Any, ...], expected: str) -> None:
    with pytest.raises(LlmError, match=expected):
        await ClaudeCodeLlm(FakeQuery(*messages)).complete_json(REQUEST)


async def test_unusable_reply_keeps_the_usage_it_spent() -> None:
    with pytest.raises(LlmError) as raised:
        await ClaudeCodeLlm(FakeQuery(result(None))).complete_json(REQUEST)
    assert raised.value.usage is not None
    assert raised.value.usage.output_tokens == 200


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (CLINotFoundError("missing"), "Claude Code"),
        (ProcessError("boom", exit_code=1, stderr="not logged in"), "boom"),
    ],
)
async def test_sdk_failures_raise_llm_error(error: Exception, expected: str) -> None:
    with pytest.raises(LlmError, match=expected):
        await ClaudeCodeLlm(FakeQuery(raises=error)).complete_json(REQUEST)


@pytest.mark.parametrize(
    ("raw", "plain"),
    [
        (
            "Claude Code returned an error result: Not logged in · Please run /login",
            "로그인이 풀려",
        ),
        ("Claude usage limit reached. Your limit will reset at 3am", "사용 한도"),
    ],
)
async def test_known_failures_are_led_by_what_they_mean(raw: str, plain: str) -> None:
    """The report on the web showed the raw English line and nothing else."""
    failing = FakeQuery(result(None, is_error=True, errors=[raw]))
    with pytest.raises(LlmError) as raised:
        await ClaudeCodeLlm(failing).complete_json(REQUEST)
    message = str(raised.value)
    assert plain in message and raw in message and message.index(plain) < message.index(raw)


async def test_usage_without_a_breakdown_counts_zero_tokens() -> None:
    reply = await ClaudeCodeLlm(FakeQuery(result({"answer": "x"}, model_usage=None))).complete_json(
        REQUEST
    )
    assert reply.usage.input_tokens == 0 and reply.usage.output_tokens == 0
