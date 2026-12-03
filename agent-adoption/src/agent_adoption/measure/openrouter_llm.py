"""The `openrouter` backend: other vendors' models behind the same `LlmClient`.

Used to check that a result is not specific to one vendor's models. OpenRouter's
chat-completions endpoint takes the reply's JSON Schema (`response_format`), and
`provider.require_parameters` keeps the request away from hosts that would ignore
it. The API key comes from the OPENROUTER_API_KEY environment variable only.
Cost is what OpenRouter reports for the call (`usage.cost`, in USD).
"""

import asyncio
import base64
import json
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from agent_adoption.measure.llm import ImagePart, LlmError, LlmReply, LlmRequest, TextPart
from agent_adoption.models import LlmUsage

API_URL = "https://openrouter.ai/api/v1/chat/completions"
KEY_ENV = "OPENROUTER_API_KEY"
_RETRY_STATUS = frozenset({408, 429, 502, 503, 504})
_RETRY_WAITS_S = (3.0, 15.0)  # two more attempts after a rate limit or a busy host
_CUT_OFF = frozenset({"length", "content_filter"})

Sleep = Callable[[float], Awaitable[None]]


class OpenRouterLlm:
    def __init__(
        self,
        api_key: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Sleep = asyncio.sleep,
        timeout_s: float = 180.0,
    ) -> None:
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._transport = transport
        self._sleep = sleep
        self._timeout_s = timeout_s

    async def complete_json(self, request: LlmRequest) -> LlmReply:
        body = await self._post(_payload(request))
        if "error" in body:
            raise LlmError(f"모델 호출 실패: {_error_message(body)}")
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LlmError("모델 응답에 choices가 없습니다.")
        usage = _usage(request.model, body.get("usage"))
        finish_reason = choices[0].get("finish_reason")
        if finish_reason in _CUT_OFF:
            reason = f"모델 응답을 쓸 수 없습니다 (finish_reason: {finish_reason})"
            raise LlmError(reason, usage)
        text = (choices[0].get("message") or {}).get("content")
        if not isinstance(text, str) or not text.strip():
            raise LlmError("모델 응답이 비어 있습니다.", usage)
        return LlmReply(data=_parse(text, usage), usage=usage)

    async def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        waits = (*_RETRY_WAITS_S, None)
        async with httpx.AsyncClient(
            transport=self._transport, timeout=self._timeout_s, headers=self._headers
        ) as client:
            for wait in waits:
                try:
                    response = await client.post(API_URL, json=payload)
                except httpx.HTTPError as exc:
                    raise LlmError(f"모델 호출 실패: {type(exc).__name__}: {exc}") from None
                if response.status_code in _RETRY_STATUS and wait is not None:
                    await self._sleep(wait)
                    continue
                return _body(response)
        raise AssertionError("unreachable")  # pragma: no cover


def _payload(request: LlmRequest) -> dict[str, Any]:
    return {
        "model": request.model,
        "max_tokens": request.max_tokens,
        "messages": [
            {"role": "system", "content": request.system},
            {"role": "user", "content": [_content(part) for part in request.parts]},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "reply", "strict": True, "schema": dict(request.schema)},
        },
        "provider": {"require_parameters": True},
        "usage": {"include": True},
    }


def _content(part: TextPart | ImagePart) -> dict[str, Any]:
    if isinstance(part, TextPart):
        return {"type": "text", "text": part.text}
    encoded = base64.standard_b64encode(part.jpeg).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}}


def _body(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        body = None
    if response.status_code >= 400:
        detail = _error_message(body) if isinstance(body, dict) else response.text[:200]
        raise LlmError(f"모델 호출 실패 (HTTP {response.status_code}): {detail}")
    if not isinstance(body, dict):
        raise LlmError("모델 응답이 JSON 객체가 아닙니다.")
    return body


def _error_message(body: dict[str, Any]) -> str:
    error = body.get("error")
    if isinstance(error, dict):
        return str(error.get("message") or error)
    return str(error or body)[:200]


def _usage(model: str, usage: object) -> LlmUsage:
    fields = usage if isinstance(usage, dict) else {}
    cost = fields.get("cost")
    return LlmUsage(
        model=model,
        input_tokens=int(fields.get("prompt_tokens") or 0),
        output_tokens=int(fields.get("completion_tokens") or 0),
        cost_usd=float(cost) if isinstance(cost, int | float) else None,
    )


def _parse(text: str, usage: LlmUsage) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LlmError(f"모델 응답이 JSON이 아닙니다: {exc}", usage) from None
    if not isinstance(data, dict):
        raise LlmError("모델 응답이 JSON 객체가 아닙니다.", usage)
    return data
