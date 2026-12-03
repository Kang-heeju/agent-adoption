"""The `openrouter` backend: one chat-completions call in, schema-checked JSON out."""

import json
from collections.abc import Callable

import httpx
import pytest

from agent_adoption.measure.llm import ImagePart, LlmError, LlmRequest, TextPart
from agent_adoption.measure.openrouter_llm import OpenRouterLlm

SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}
REQUEST = LlmRequest(
    model="openai/gpt-test",
    system="페이지 내용만 보고 답하세요.",
    parts=(TextPart("질문: 가격은?"), ImagePart(b"\xff\xd8jpeg")),
    schema=SCHEMA,
    max_tokens=512,
)

Handler = Callable[[httpx.Request], httpx.Response]


def completion(
    content: str | None, finish_reason: str = "stop", cost: float | None = 0.0012
) -> dict[str, object]:
    usage: dict[str, object] = {"prompt_tokens": 120, "completion_tokens": 30}
    if cost is not None:
        usage["cost"] = cost
    return {
        "id": "gen-1",
        "model": "openai/gpt-test",
        "choices": [
            {"finish_reason": finish_reason, "message": {"role": "assistant", "content": content}}
        ],
        "usage": usage,
    }


async def no_sleep(_seconds: float) -> None:
    return None


def client(handler: Handler) -> OpenRouterLlm:
    return OpenRouterLlm("test-key", transport=httpx.MockTransport(handler), sleep=no_sleep)


async def test_sends_schema_system_and_parts_and_returns_parsed_json() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=completion('{"answer": "9,900원"}'))

    reply = await client(handler).complete_json(REQUEST)

    assert reply.data == {"answer": "9,900원"}
    assert (reply.usage.model, reply.usage.input_tokens, reply.usage.output_tokens) == (
        "openai/gpt-test",
        120,
        30,
    )
    assert reply.usage.cost_usd == pytest.approx(0.0012)
    sent = json.loads(seen[0].content)
    assert seen[0].headers["authorization"] == "Bearer test-key"
    assert sent["model"] == "openai/gpt-test"
    assert sent["max_tokens"] == 512
    assert sent["response_format"]["type"] == "json_schema"
    assert sent["response_format"]["json_schema"]["strict"] is True
    assert sent["response_format"]["json_schema"]["schema"] == SCHEMA
    assert sent["provider"] == {"require_parameters": True}
    assert sent["messages"][0] == {"role": "system", "content": "페이지 내용만 보고 답하세요."}
    text, image = sent["messages"][1]["content"]
    assert text == {"type": "text", "text": "질문: 가격은?"}
    assert image["type"] == "image_url"
    assert image["image_url"]["url"].startswith("data:image/jpeg;base64,")


async def test_cost_is_unknown_when_the_reply_has_none() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=completion('{"answer": "x"}', cost=None))

    reply = await client(handler).complete_json(REQUEST)

    assert reply.usage.cost_usd is None


async def test_http_error_becomes_llm_error_with_the_service_message() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(402, json={"error": {"code": 402, "message": "Insufficient credits"}})

    with pytest.raises(LlmError, match=r"HTTP 402.*Insufficient credits"):
        await client(handler).complete_json(REQUEST)


async def test_error_body_with_status_200_is_an_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"error": {"code": 502, "message": "Provider returned error"}}
        )

    with pytest.raises(LlmError, match="Provider returned error"):
        await client(handler).complete_json(REQUEST)


async def test_retries_rate_limits_then_succeeds() -> None:
    calls: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(429, json={"error": {"message": "Rate limited"}})
        return httpx.Response(200, json=completion('{"answer": "x"}'))

    reply = await client(handler).complete_json(REQUEST)

    assert reply.data == {"answer": "x"}
    assert len(calls) == 3


async def test_gives_up_after_the_last_retry() -> None:
    calls: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(503, json={"error": {"message": "Overloaded"}})

    with pytest.raises(LlmError, match="HTTP 503"):
        await client(handler).complete_json(REQUEST)
    assert len(calls) == 3


async def test_network_failure_becomes_llm_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    with pytest.raises(LlmError, match="ConnectError"):
        await client(handler).complete_json(REQUEST)


@pytest.mark.parametrize("finish_reason", ["length", "content_filter"])
async def test_cut_off_reply_is_an_error_that_keeps_usage(finish_reason: str) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=completion('{"answer": "9', finish_reason=finish_reason))

    with pytest.raises(LlmError, match=finish_reason) as caught:
        await client(handler).complete_json(REQUEST)
    assert caught.value.usage is not None
    assert caught.value.usage.input_tokens == 120


async def test_empty_or_non_json_reply_is_an_error() -> None:
    def empty(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=completion(None))

    def prose(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=completion("가격은 9,900원입니다."))

    with pytest.raises(LlmError, match="비어"):
        await client(empty).complete_json(REQUEST)
    with pytest.raises(LlmError, match="JSON"):
        await client(prose).complete_json(REQUEST)


async def test_reply_without_choices_is_an_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "gen-1"})

    with pytest.raises(LlmError, match="choices"):
        await client(handler).complete_json(REQUEST)
