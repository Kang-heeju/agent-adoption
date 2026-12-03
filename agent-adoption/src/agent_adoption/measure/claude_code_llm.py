"""`LlmClient` on the local Claude Code login (Claude Agent SDK), billed to the subscription.

Each request is one tool-free run: only the caller's system prompt, the request
parts, and the structured-output tool. Nothing from this machine leaks in (no
CLAUDE.md, hooks, plugins, or MCP servers), page text is delivered verbatim (no
`/command` or `@file` expansion), and an empty working directory keeps the
environment block neutral. Claude Code still adds a fixed preamble (about 800
tokens: SDK identity line, environment, date, account email) to every call, the
same for every page and condition, so comparisons between runs are unaffected.

ANTHROPIC_API_KEY is blanked for the child process so a key set for the `api`
backend never turns these calls into API charges. Token counts are reported as
usual; `cost_usd` is what the same tokens would cost on the API (list price,
cache discounts ignored), not a charge.
"""

import re
import tempfile
from collections.abc import AsyncIterable, AsyncIterator, Mapping
from typing import Any, Protocol

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKError, CLINotFoundError, ResultMessage
from claude_agent_sdk import query as sdk_query

from agent_adoption.measure.llm import LlmError, LlmReply, LlmRequest, content_block, cost_usd
from agent_adoption.models import LlmUsage

_CHILD_ENV = {
    "ANTHROPIC_API_KEY": "",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",  # no background model calls per run
}
_NO_SESSION_FILES = {"no-session-persistence": None}
# What the raw error means for someone reading the report on the web: the two
# failures a deployed server actually meets. The raw text stays, after it.
_PLAIN_CAUSES = (
    (
        re.compile(r"not logged in|/login|authenticat|unauthorized", re.IGNORECASE),
        "분석 서버의 모델 로그인이 풀려 있습니다 (운영자가 다시 로그인해야 합니다)",
    ),
    (
        re.compile(r"usage limit|rate limit|limit reached|overloaded|quota", re.IGNORECASE),
        "모델 사용 한도에 걸렸거나 모델 서버가 혼잡합니다. 잠시 후 다시 시도해 주세요",
    ),
)


class QueryFn(Protocol):
    def __call__(
        self, *, prompt: AsyncIterable[dict[str, Any]], options: ClaudeAgentOptions
    ) -> AsyncIterator[Any]: ...


class ClaudeCodeLlm:
    def __init__(self, run_query: QueryFn = sdk_query) -> None:
        self._query = run_query

    async def complete_json(self, request: LlmRequest) -> LlmReply:
        with tempfile.TemporaryDirectory(prefix="agent-adoption-") as workdir:
            result = await self._run(request, workdir)
        usage = _usage(request.model, result.model_usage)
        if result.is_error or result.subtype != "success":
            detail = "; ".join(result.errors or []) or result.subtype
            raise LlmError(_explained(f"Claude Code 실행 실패 ({result.subtype}): {detail}"), usage)
        if not isinstance(result.structured_output, dict):
            raise LlmError("모델 응답이 JSON 객체가 아닙니다.", usage)
        return LlmReply(data=result.structured_output, usage=usage)

    async def _run(self, request: LlmRequest, workdir: str) -> ResultMessage:
        result: ResultMessage | None = None
        try:
            async for message in self._query(
                prompt=_prompt(request), options=_options(request, workdir)
            ):
                if isinstance(message, ResultMessage):
                    result = message
        except CLINotFoundError:
            raise LlmError(
                "Claude Code를 찾지 못했습니다. 설치 후 `claude`로 로그인하세요."
            ) from None
        except ClaudeSDKError as exc:
            message = f"Claude Code 호출 실패: {type(exc).__name__}: {exc}"
            raise LlmError(_explained(message)) from None
        if result is None:
            raise LlmError("Claude Code 실행 결과를 받지 못했습니다.")
        return result


def _explained(raw: str) -> str:
    """The raw error, led by what it means when it is one of the known causes."""
    for pattern, cause in _PLAIN_CAUSES:
        if pattern.search(raw):
            return f"{cause} ({raw})"
    return raw


def _options(request: LlmRequest, workdir: str) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        model=request.model,
        system_prompt=request.system,
        output_format={"type": "json_schema", "schema": dict(request.schema)},
        tools=[],
        mcp_servers={},
        strict_mcp_config=True,
        setting_sources=[],
        verbatim_prompts=True,
        thinking={"type": "disabled"},
        cwd=workdir,
        env={**_CHILD_ENV, "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(request.max_tokens)},
        extra_args=dict(_NO_SESSION_FILES),
    )


async def _prompt(request: LlmRequest) -> AsyncIterator[dict[str, Any]]:
    yield {
        "type": "user",
        "message": {"role": "user", "content": [content_block(part) for part in request.parts]},
        "parent_tool_use_id": None,
        "session_id": "default",
    }


def _usage(model: str, model_usage: Mapping[str, Mapping[str, Any]] | None) -> LlmUsage:
    """Tokens over every model the run used; cache reads and writes count as input."""
    breakdown = list((model_usage or {}).values())
    input_tokens = sum(
        int(part.get(key, 0))
        for part in breakdown
        for key in ("inputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")
    )
    output_tokens = sum(int(part.get("outputTokens", 0)) for part in breakdown)
    return LlmUsage(
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=cost_usd(model, input_tokens, output_tokens),
    )
