"""Comprehension accuracy: can an agent answer the ground-truth questions from what
web fetch gives it?

The answering model sees only webfetch.md, the way an agent reads a fetched page,
and must say null when the page does not tell. Answers are graded mechanically,
and each item carries the static check's cause, so a wrong answer comes with the
reason the information never reached the agent.
"""

from pathlib import Path
from typing import Any

from agent_adoption.checks.fact_locator import locate_facts
from agent_adoption.checks.page_texts import load_page_texts
from agent_adoption.config import MeasureConfig
from agent_adoption.measure.grading import is_correct
from agent_adoption.measure.llm import LlmClient, LlmError, LlmRequest, TextPart
from agent_adoption.measure.usage import total_usage
from agent_adoption.models import (
    AccuracyItem,
    AccuracyReport,
    FactCause,
    GroundTruth,
    LlmUsage,
    PageSnapshot,
)

NOT_FETCHED = "에이전트가 페이지를 받지 못해 질문하지 않았습니다 (모두 오답 처리)."

SYSTEM_PROMPT = """\
당신은 사용자를 대신해 상품 페이지를 web fetch로 읽은 AI 쇼핑 도우미입니다.
<page> 안의 내용만 근거로 각 질문에 답하세요.
- 페이지에 답이 없거나 확실하지 않으면 answer를 null로 둡니다.
- 추측하거나 일반 상식으로 채우지 않습니다.
- 답은 페이지에 적힌 표기(숫자, 단위)를 그대로 짧게 씁니다.
"""


async def measure_accuracy(
    directory: Path,
    snapshot: PageSnapshot,
    truth: GroundTruth,
    llm: LlmClient,
    config: MeasureConfig,
) -> AccuracyReport:
    if truth.url != snapshot.url:
        raise ValueError(f"정답 URL({truth.url})이 스냅샷 URL({snapshot.url})과 다릅니다.")
    texts = load_page_texts(directory, snapshot)
    causes = {location.fact_key: location.cause for location in locate_facts(texts, truth)}
    markdown = _webfetch_markdown(directory, snapshot)
    if not truth.facts:
        return AccuracyReport(model=config.answer_model, trials=0, accuracy=None)
    if markdown is None:
        return _not_fetched(truth, causes, config)
    request = _request(snapshot.url, markdown, truth, config)
    items: list[AccuracyItem] = []
    usages: list[LlmUsage] = []
    errors: list[str] = []
    for trial in range(config.trials):
        try:
            reply = await llm.complete_json(request)
        except LlmError as exc:
            errors.append(f"시행 {trial + 1}: {exc}")
            usages.extend([exc.usage] if exc.usage else [])
            continue
        usages.append(reply.usage)
        items.extend(_grade(truth, _answers(reply.data), causes, trial))
    return AccuracyReport(
        model=config.answer_model,
        trials=len({item.trial for item in items}),
        items=tuple(items),
        accuracy=_accuracy(items),
        usage=total_usage(usages),
        errors=tuple(errors),
    )


def _webfetch_markdown(directory: Path, snapshot: PageSnapshot) -> str | None:
    if not snapshot.has_agent_view or snapshot.webfetch is None:
        return None
    name = snapshot.webfetch.markdown_file
    path = directory / name if name else None
    return path.read_text(encoding="utf-8") if path and path.is_file() else None


def _not_fetched(
    truth: GroundTruth, causes: dict[str, FactCause], config: MeasureConfig
) -> AccuracyReport:
    items = _grade(truth, {}, causes, trial=0)
    return AccuracyReport(
        model=config.answer_model,
        trials=0,
        items=tuple(items),
        accuracy=0.0,
        errors=(NOT_FETCHED,),
    )


def _request(url: str, markdown: str, truth: GroundTruth, config: MeasureConfig) -> LlmRequest:
    questions = "\n".join(f"- {fact.key}: {fact.question}" for fact in truth.facts)
    prompt = f'<page url="{url}">\n{markdown}\n</page>\n\n질문 (key: 질문):\n{questions}'
    return LlmRequest(
        model=config.answer_model,
        system=SYSTEM_PROMPT,
        parts=(TextPart(prompt),),
        schema=_answers_schema([fact.key for fact in truth.facts]),
        max_tokens=config.answer_max_tokens,
    )


def _answers_schema(keys: list[str]) -> dict[str, object]:
    answer = {
        "type": "object",
        "properties": {
            "key": {"type": "string", "enum": keys},
            "answer": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        },
        "required": ["key", "answer"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"answers": {"type": "array", "items": answer}},
        "required": ["answers"],
        "additionalProperties": False,
    }


def _answers(data: dict[str, Any]) -> dict[str, str | None]:
    found: dict[str, str | None] = {}
    for entry in data.get("answers") or []:
        if isinstance(entry, dict) and isinstance(entry.get("key"), str):
            answer = entry.get("answer")
            found[entry["key"]] = answer.strip() or None if isinstance(answer, str) else None
    return found


def _grade(
    truth: GroundTruth, answers: dict[str, str | None], causes: dict[str, FactCause], trial: int
) -> list[AccuracyItem]:
    return [
        AccuracyItem(
            fact_key=fact.key,
            trial=trial,
            question=fact.question,
            expected=fact.value,
            answered=answers.get(fact.key),
            correct=is_correct(fact.value, answers.get(fact.key), fact.category),
            cause=causes.get(fact.key),
        )
        for fact in truth.facts
    ]


def _accuracy(items: list[AccuracyItem]) -> float | None:
    if not items:
        return None
    return sum(item.correct for item in items) / len(items)
