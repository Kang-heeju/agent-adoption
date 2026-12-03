"""LLM fix: one short product introduction written from the ground truth only.

The template fixes restate facts as a table; this asks a model to say the same
facts as sentences a shopper (and a shopping agent) reads first. The sentence is
checked like any edit before it may be used: a number that is not on the page,
a superlative, or words addressed to AI agents and it is dropped. So is a
sentence that quotes a fact only in part: in the week 4 pilot "[매일] 매일두유
99.9% (190mL X 24개)" came back split around a particle, and agents then
answered with the split form. Sitting at the top, a paraphrase misleads more
than it helps.
"""

import re
from collections.abc import Iterable

from agent_adoption.config import ImproveConfig
from agent_adoption.improve.html_edit import insert_at_body_start
from agent_adoption.improve.invariance import check_invariance
from agent_adoption.matching import TextIndex
from agent_adoption.measure.llm import LlmClient, LlmRequest, TextPart
from agent_adoption.models import Fact, GroundTruth, LlmUsage
from agent_adoption.models.improve import InvarianceReport
from agent_adoption.models.static_check import FactLocation

MAX_SUMMARY_CHARS = 300
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")

SYSTEM_PROMPT = """\
당신은 상품 상세페이지의 소개 문구를 다듬는 편집자입니다. 주어진 사실만으로 이 상품을 소개하는
한국어 문장을 두세 개 씁니다.
- 사실의 값은 주어진 표기 그대로, 나누거나 줄이거나 바꾸지 않고 한 덩어리로 씁니다.
  예: 상품명이 "[매일] 매일두유 99.9% (190mL X 24개)"이면 그 표기 전체를, 배송비가 "무료배송"이면
  "무료배송"을 씁니다. 새 숫자, 비교, 추측을 넣지 않습니다.
- 주어진 사실에 없는 장점·느낌·용도 묘사("편안한", "튼튼한", "선물용으로 좋은")를 덧붙이지 않습니다.
- "최고", "최저가", "1위" 같은 과장이나 광고 문구를 쓰지 않습니다.
- 독자에게 권하거나 지시하지 않습니다("확인해 주세요", "추천합니다" 금지). AI나 에이전트를
  언급하지 않습니다. "~입니다" 체의 사실 서술만 씁니다.
- 300자 이내.
"""

SUMMARY_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"summary": {"type": "string"}},
    "required": ["summary"],
    "additionalProperties": False,
}


async def write_summary(
    truth: GroundTruth,
    llm: LlmClient,
    config: ImproveConfig,
    *,
    raw_html: str,
    rendered_text: str | None,
    facts: tuple[Fact, ...] | None = None,
) -> tuple[str | None, InvarianceReport | None, LlmUsage]:
    """The checked sentence (None if it failed), the failing check, and the usage.

    `facts` are the ones the model may restate (default: all of the truth).
    """
    given = truth.facts if facts is None else facts
    facts_text = "\n".join(f"- {fact.label}: {fact.value}" for fact in given)
    reply = await llm.complete_json(
        LlmRequest(
            model=config.summary_model,
            system=SYSTEM_PROMPT,
            parts=(TextPart(f"상품 사실:\n{facts_text}"),),
            schema=SUMMARY_SCHEMA,
            max_tokens=config.summary_max_tokens,
        )
    )
    text = " ".join(str(reply.data.get("summary", "")).split())[:MAX_SUMMARY_CHARS]
    if not text:
        return None, None, reply.usage
    trial = insert_at_body_start(raw_html, f"<p>{text}</p>")
    report = check_invariance(raw_html, trial, rendered_text=rendered_text, truth=truth)
    partial = partially_quoted(text, truth)
    if partial:
        report = report.updated(passed=False, changed_values=partial)
    return (text, None, reply.usage) if report.passed else (None, report, reply.usage)


def quotable_facts(truth: GroundTruth, locations: Iterable[FactLocation]) -> tuple[Fact, ...]:
    """Facts the sentence may restate: reviewed ones, and ones the page's own text backs.

    A value nobody reviewed that is in no text of the page (a model read it off an
    image, or misread it) must not be written into the copy. With a number it fails
    the check and takes the whole sentence with it ("95 kcal" on a page analysed
    from the web left it with no fix at all); without one it would slip through and
    count as an improvement. The model's own image flag is not trusted for this.
    """
    backed = {loc.fact_key for loc in locations if loc.in_raw_text or loc.in_rendered_text}
    return tuple(fact for fact in truth.facts if fact.reviewed or fact.key in backed)


def partially_quoted(text: str, truth: GroundTruth) -> tuple[str, ...]:
    """Fact values whose numbers the text uses without quoting the value verbatim.

    Numbers inside other values quoted in full do not count ("24" of a product
    name "...(190mL X 24개)" is not a partial "박스(24개)").
    """
    index = TextIndex(text)
    rest = text
    for fact in sorted(truth.facts, key=lambda fact: -len(fact.value)):
        rest = rest.replace(fact.value, " ")
    rest_index = TextIndex(rest)
    return tuple(
        fact.value
        for fact in truth.facts
        if not index.contains(fact.value)
        and any(rest_index.contains(number) for number in _NUMBER.findall(fact.value))
    )
