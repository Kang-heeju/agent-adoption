from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from agent_adoption.measure.llm import LlmError, LlmReply, LlmRequest
from agent_adoption.models import LlmUsage

Responder = Callable[[LlmRequest], dict[str, Any]]


@dataclass
class FakeLlm:
    """Answers with canned JSON and records every request; raises if told to."""

    respond: Responder
    fail_with: list[str | None] = field(default_factory=list)  # per call; None: succeed
    requests: list[LlmRequest] = field(default_factory=list)

    async def complete_json(self, request: LlmRequest) -> LlmReply:
        self.requests.append(request)
        failure = self.fail_with.pop(0) if self.fail_with else None
        usage = LlmUsage(model=request.model, input_tokens=100, output_tokens=10, cost_usd=0.001)
        if failure is not None:
            raise LlmError(failure, usage)
        return LlmReply(data=self.respond(request), usage=usage)
