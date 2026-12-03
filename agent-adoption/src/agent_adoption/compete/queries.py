"""Search queries a shopper would ask, generated from the ground truth.

The query describes the need (category, price range, key specs or use), never
the product itself: with a brand, product name or model number in it the search
would simply return our page and the competition would be decided before it
starts. Queries naming a model-number-like token from the ground truth are
dropped; people review the rest (질의 검수).
"""

import re
from typing import Any

from agent_adoption.config import CompeteConfig
from agent_adoption.measure.llm import LlmClient, LlmError, LlmRequest, TextPart
from agent_adoption.models import FactCategory, GroundTruth, LlmUsage, QuerySet, SearchQuery

MAX_QUERY_CHARS = 200
# Tokens with both letters and digits ("GS600B", "SW-300"), or long digit runs. A
# number with a unit ("256GB", "190mL", "5000mAh") describes, not identifies: the
# week 5 run dropped every iPhone query for saying "256GB".
_MODEL_NUMBER = re.compile(r"(?=[A-Za-z0-9-]*\d)(?=[A-Za-z0-9-]*[A-Za-z])[A-Za-z0-9-]{4,}|\d{5,}")
# A number with a unit of measure, not letters in general: "2000D" is a model.
_QUANTITY = re.compile(
    r"\d+(?:[.,]\d+)*(?:[KMGT]B|m[lL]|[kKmM]?[gG]|[cmk]?m|[lL]|[kK]?W|mAh|Wh|V|[MG]?Hz|inch|K|MP)",
)
_IDENTIFYING = (FactCategory.NAME, FactCategory.SPEC, FactCategory.OTHER)
# Asked for on top of what is needed: with one query per page, the one query being
# dropped (it named "KF94") left the page with no adoption measurement at all.
SPARE_CANDIDATES = 2

SYSTEM_PROMPT = """\
당신은 온라인 쇼핑 질의를 만드는 연구 보조원입니다. 상품 정보가 주어지면, 이 상품이 후보로
나올 만한 상황에서 실제 구매자가 AI 쇼핑 도우미나 검색창에 입력할 법한 한국어 질의를 만듭니다.

규칙:
- 상품을 특정하는 말은 쓰지 않습니다: 브랜드, 상품명, 모델명, 품번, 쇼핑몰 이름.
- 상품 종류(카테고리)를 반드시 넣고, 가격대("2만원대", "10만원 이하")나 핵심 스펙·용도를
  한두 개 넣습니다.
- 가격대는 판매가를 포함하는 넓은 범위로 씁니다. 정확한 가격을 쓰지 않습니다.
- 사람이 실제로 쓰는 짧고 자연스러운 문장으로, 60자 이내.
  예: "10만원대 캠핑용 블루투스 스피커 추천해줘"
- search_terms: AI 도우미가 이 질문에 답하려고 검색엔진에 보낼 검색어. "추천해줘" 같은 말과
  "이하", "정도" 같은 조사를 빼고 상품 종류와 핵심 조건만 6단어 이내로 씁니다.
  예: "캠핑 블루투스 스피커 10만원대"
- rationale에는 어떤 정보를 바탕으로 만들었는지 짧게 적습니다.
"""


def queries_schema(count: int) -> dict[str, object]:
    query = {
        "type": "object",
        "properties": {
            "text": {"type": "string"},
            "search_terms": {"type": "string"},
            "rationale": {"type": "string"},
        },
        "required": ["text", "search_terms", "rationale"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"queries": {"type": "array", "items": query, "description": f"{count}개"}},
        "required": ["queries"],
        "additionalProperties": False,
    }


async def generate_queries(truth: GroundTruth, llm: LlmClient, config: CompeteConfig) -> QuerySet:
    """Raises ValueError without facts, LlmError when no usable query comes back."""
    if not truth.facts:
        raise ValueError("정답 항목이 없어 질의를 만들 수 없습니다.")
    facts = "\n".join(f"- {fact.label}: {fact.value}" for fact in truth.facts)
    candidates = config.queries_per_page + SPARE_CANDIDATES
    banned = ", ".join(sorted(identifying_tokens(truth)))
    prompt = (
        f"상품 정보:\n{facts}\n\n"
        f"서로 다른 질의 {candidates}개를 만드세요. 가장 자연스러운 것부터 씁니다."
        + (f"\n질의와 search_terms에 쓰면 안 되는 표기(상품을 특정함): {banned}" if banned else "")
    )
    request = LlmRequest(
        model=config.query_model,
        system=SYSTEM_PROMPT,
        parts=(TextPart(prompt),),
        schema=queries_schema(candidates),
        max_tokens=config.query_max_tokens,
    )
    reply = await llm.complete_json(request)
    queries = _queries(reply.data, reply.usage, truth)[: config.queries_per_page]
    return QuerySet(
        url=truth.url, queries=queries, generator_model=config.query_model, usage=reply.usage
    )


def identifying_tokens(truth: GroundTruth) -> frozenset[str]:
    """Model-number-like tokens of the product, lowercased."""
    values = (fact.value for fact in truth.facts if fact.category in _IDENTIFYING)
    tokens = (token for value in values for token in _MODEL_NUMBER.findall(value))
    return frozenset(token.lower() for token in tokens if not _QUANTITY.fullmatch(token))


def names_product(text: str, tokens: frozenset[str]) -> bool:
    lowered = text.lower()
    return any(token in lowered for token in tokens)


def _usable(text: str, tokens: frozenset[str]) -> bool:
    return bool(text) and len(text) <= MAX_QUERY_CHARS and not names_product(text, tokens)


def _queries(data: dict[str, Any], usage: LlmUsage, truth: GroundTruth) -> tuple[SearchQuery, ...]:
    entries = data.get("queries")
    if not isinstance(entries, list):
        raise LlmError("모델 응답에 queries 목록이 없습니다.", usage)
    tokens = identifying_tokens(truth)
    found: list[SearchQuery] = []
    for entry in entries:
        text = " ".join(str(entry.get("text", "")).split()) if isinstance(entry, dict) else ""
        terms = " ".join(str(entry.get("search_terms", "")).split()) if text else ""
        if not _usable(text, tokens) or (terms and not _usable(terms, tokens)):
            continue
        if text not in (query.text for query in found):
            rationale = str(entry.get("rationale") or "").strip() or None
            found.append(SearchQuery(text=text, search_terms=terms or None, rationale=rationale))
    if not found:
        raise LlmError("쓸 수 있는 질의가 없습니다 (비었거나 상품을 특정함).", usage)
    return tuple(found)
