"""One way to call a language model: a prompt in, schema-checked JSON out.

Measurements depend on the `LlmClient` protocol, so tests use a fake and the
model vendor or billing path can change without touching them. `AnthropicLlm`
(the `api` backend) uses structured outputs (`output_config.format`) so replies
always parse against the schema. The API key comes from the ANTHROPIC_API_KEY
environment variable only. `claude_code_llm.ClaudeCodeLlm` is the `max` backend.
"""

import base64
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

import anthropic
from anthropic import AsyncAnthropic
from anthropic.types import ImageBlockParam, MessageParam, OutputConfigParam, TextBlockParam

from agent_adoption.models import LlmUsage

# USD per million tokens (input, output), standard API pricing as of 2026-10-08
# (Haiku 5.5 added 11/13; its price doubles past 100K input tokens, which our pages never reach).
# https://platform.claude.com/docs/en/about-claude/pricing
MODEL_PRICES: Mapping[str, tuple[float, float]] = {
    "claude-fable-5-1": (10.0, 50.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-haiku-4-5-20251001": (1.0, 5.0),
    "claude-haiku-4-5": (1.0, 5.0),
}
_PER_MILLION = 1_000_000


class LlmError(Exception):
    """The model call gave no usable answer; the message is user-facing.

    `usage` is set when the call was billed anyway (refusal, cut-off reply).
    """

    def __init__(self, message: str, usage: LlmUsage | None = None) -> None:
        super().__init__(message)
        self.usage = usage


@dataclass(frozen=True)
class TextPart:
    text: str


@dataclass(frozen=True)
class ImagePart:
    jpeg: bytes


@dataclass(frozen=True)
class LlmRequest:
    model: str
    system: str
    parts: tuple[TextPart | ImagePart, ...]
    schema: Mapping[str, object]  # JSON Schema of the reply (structured-output subset)
    max_tokens: int


@dataclass(frozen=True)
class LlmReply:
    data: dict[str, Any]
    usage: LlmUsage


class LlmClient(Protocol):
    async def complete_json(self, request: LlmRequest) -> LlmReply: ...


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float | None:
    prices = MODEL_PRICES.get(model)
    if prices is None:
        return None
    return (input_tokens * prices[0] + output_tokens * prices[1]) / _PER_MILLION


class AnthropicLlm:
    def __init__(self, client: AsyncAnthropic | None = None) -> None:
        self._client = client if client is not None else AsyncAnthropic()

    async def complete_json(self, request: LlmRequest) -> LlmReply:
        message: MessageParam = {
            "role": "user",
            "content": [content_block(part) for part in request.parts],
        }
        output: OutputConfigParam = {
            "format": {"type": "json_schema", "schema": dict(request.schema)}
        }
        try:
            response = await self._client.messages.create(
                model=request.model,
                max_tokens=request.max_tokens,
                system=request.system,
                messages=[message],
                output_config=output,
            )
        except anthropic.APIStatusError as exc:
            raise LlmError(f"모델 호출 실패 (HTTP {exc.status_code}): {exc.message}") from None
        except anthropic.APIError as exc:
            raise LlmError(f"모델 호출 실패: {type(exc).__name__}: {exc.message}") from None
        usage = LlmUsage(
            model=request.model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cost_usd=cost_usd(
                request.model, response.usage.input_tokens, response.usage.output_tokens
            ),
        )
        if response.stop_reason in ("refusal", "max_tokens"):
            reason = f"모델 응답을 쓸 수 없습니다 (stop_reason: {response.stop_reason})"
            raise LlmError(reason, usage)
        text = "".join(block.text for block in response.content if block.type == "text")
        return LlmReply(data=_parse(text, usage), usage=usage)


def content_block(part: TextPart | ImagePart) -> TextBlockParam | ImageBlockParam:
    if isinstance(part, TextPart):
        return {"type": "text", "text": part.text}
    encoded = base64.standard_b64encode(part.jpeg).decode("ascii")
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": "image/jpeg", "data": encoded},
    }


def _parse(text: str, usage: LlmUsage) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LlmError(f"모델 응답이 JSON이 아닙니다: {exc}", usage) from None
    if not isinstance(data, dict):
        raise LlmError("모델 응답이 JSON 객체가 아닙니다.", usage)
    return data
