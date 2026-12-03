"""Ground truth: a strong model reads what humans see and lists the key facts.

Input is the rendered text plus screenshot tiles, so facts that exist only inside
images are included too (plan: 정답 추출). The output is a draft: people review it
before the evaluation set is used.
"""

import re
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from agent_adoption.config import MeasureConfig
from agent_adoption.matching import TextIndex
from agent_adoption.measure.llm import ImagePart, LlmClient, LlmError, LlmRequest, TextPart
from agent_adoption.measure.tiles import tile_screenshot
from agent_adoption.models import Fact, FactCategory, GroundTruth, PageSnapshot
from agent_adoption.store import artifact_file

_MAX_KEY_CHARS = 64
# The prompt asks for 40; past this it is a sentence, which no answer will contain.
_MAX_VALUE_CHARS = 60
_HAS_CONTENT = re.compile(r"[0-9A-Za-z가-힣]")
_NOT_KEY_CHARS = re.compile(r"[^a-z0-9_]+")

SYSTEM_PROMPT = """\
당신은 상품 상세페이지의 정답 데이터를 만드는 검수자입니다. 사람이 브라우저로 보는 화면
(렌더링 텍스트와 스크린샷)을 보고, 구매자가 AI 쇼핑 도우미에게 물어볼 만한 핵심 사실을 뽑습니다.

규칙:
- 5개에서 12개 항목. 상품명, 판매가(할인이 적용된 실제 판매가), 정가(할인 전 가격이 따로
  표시될 때), 배송비, 선택 옵션(색상·사이즈 등), 주요 스펙(모델명, 용량, 중량, 크기, 소재,
  성능 수치) 순으로 우선합니다.
- value는 question에 대한 답이 되는 가장 짧은 표기입니다. 페이지에 적힌 표기 그대로 쓰되
  (숫자, 쉼표, 단위 포함) 값 하나만, 설명 없이, 40자 이내.
  - 조건·부연은 value에 넣지 않습니다. 배송비는 "3,000원"이지 "3,000원 (4만원 이상 무료)"가
    아닙니다. 무료배송 기준이 중요하면 따로 한 항목으로 뽑습니다(label "무료배송 기준 금액",
    value "40,000원").
  - label이나 question에 이미 있는 기준을 value에 되풀이하지 않습니다. 100mL당 가격은
    label "100mL당 가격", value "414원"이지 "100mL 당 414원"이 아닙니다.
  - 문장을 value로 쓰지 않습니다. "…인 상품 발송", "…입니다"로 끝나면 값이 아닙니다.
- 옵션은 선택지를 쉼표로 나열합니다. 예: "화이트, 블랙". 선택지 안에 쉼표가 들어가는 옵션
  (예: "1,000ml")은 옵션으로 뽑지 않습니다.
- 뽑지 않는 것:
  - 로그인·회원등급·쿠폰에 따라 달라지는 가격, 적립금, 리뷰 수, 평점, 재고 수량, 남은 시간처럼
    자주 바뀌거나 사람마다 다른 값
  - 소비기한, 도착 예정일, 행사 기간처럼 날마다 바뀌는 날짜
  - 모델 착용 사이즈, 판매자 연락처, 교환·반품 안내처럼 상품 자체의 사실이 아닌 것
  - "50", "M"처럼 페이지 여러 곳에 우연히 나올 수 있는 한두 글자 값 하나만으로 된 항목
    (사이즈·색상은 선택지 전체를 옵션 한 항목으로 뽑습니다)
- 화면에서 확실히 읽히는 값만 뽑습니다. 추측하지 않습니다. 이미지 속 글자가 흐리거나 잘려
  있으면 뽑지 않습니다.
- from_image: 렌더링 텍스트에는 없고 스크린샷의 이미지 안에서만 읽은 값이면 true.
- key: 영어 소문자 snake_case. 예: sale_price, shipping_fee, battery_life
- label: 페이지에서 쓰는 항목 이름. 예: 판매가, 배송비, 블루투스 버전
- question: 값을 드러내지 않고 그 값을 답으로 요구하는 자연스러운 한국어 질문. 답이 하나로
  정해지도록 무엇을 묻는지 분명히 씁니다. 예: "이 상품의 판매가는 얼마인가요?"
"""

FACTS_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "facts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "label": {"type": "string"},
                    "value": {"type": "string"},
                    "category": {"type": "string", "enum": [c.value for c in FactCategory]},
                    "question": {"type": "string"},
                    "from_image": {"type": "boolean"},
                },
                "required": ["key", "label", "value", "category", "question", "from_image"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["facts"],
    "additionalProperties": False,
}


async def extract_ground_truth(
    directory: Path, snapshot: PageSnapshot, llm: LlmClient, config: MeasureConfig
) -> GroundTruth:
    """Raises ValueError without a render, LlmError when the model gives no usable list."""
    rendered = snapshot.rendered
    text_path = artifact_file(directory, rendered.text_file) if rendered else None
    if rendered is None or text_path is None or not text_path.is_file():
        raise ValueError("렌더링 결과가 없어 정답을 추출할 수 없습니다 (사람이 보는 화면이 기준).")
    text = text_path.read_text(encoding="utf-8")
    request = LlmRequest(
        model=config.truth_model,
        system=SYSTEM_PROMPT,
        parts=(
            TextPart(_page_text(snapshot, text, config)),
            *_screenshot_parts(directory, rendered.screenshot_file, config),
        ),
        schema=FACTS_SCHEMA,
        max_tokens=config.truth_max_tokens,
    )
    reply = await llm.complete_json(request)
    items = reply.data.get("facts")
    if not isinstance(items, list):
        raise LlmError("모델 응답에 facts 목록이 없습니다.", reply.usage)
    facts = _facts(items, TextIndex(text))
    if not facts:
        message = (
            "이 페이지에서 상품 정보를 찾지 못했습니다 (쓸 수 있는 정답 항목 0개). "
            "상품 상세페이지가 아니거나(목록·검색 화면), 쇼핑몰이 상품 대신 확인 화면을 "
            "보여 준 것으로 보입니다."
        )
        raise LlmError(message, reply.usage)
    return GroundTruth(
        url=snapshot.url, facts=facts, extractor_model=config.truth_model, usage=reply.usage
    )


def _page_text(snapshot: PageSnapshot, text: str, config: MeasureConfig) -> str:
    title = snapshot.rendered.title if snapshot.rendered else None
    clipped = text[: config.max_truth_text_chars]
    note = "" if len(text) <= len(clipped) else "\n(렌더링 텍스트가 길어 앞부분만 넣었습니다.)"
    return (
        f"URL: {snapshot.url}\n페이지 제목: {title or '-'}\n\n"
        f"<rendered_text>\n{clipped}\n</rendered_text>{note}\n\n"
        "이어지는 이미지는 같은 페이지의 전체 스크린샷을 위에서부터 차례로 자른 것입니다."
    )


def _screenshot_parts(
    directory: Path, screenshot_file: str | None, config: MeasureConfig
) -> tuple[ImagePart, ...]:
    path = artifact_file(directory, screenshot_file)
    if path is None or not path.is_file():
        return ()
    tiles = tile_screenshot(
        path.read_bytes(), tile_height=config.tile_height, max_tiles=config.max_tiles
    )
    return tuple(ImagePart(image) for image in tiles.images)


def _facts(items: list[Any], rendered: TextIndex) -> tuple[Fact, ...]:
    facts: list[Fact] = []
    for number, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        value = str(item.get("value", "")).strip()
        question = str(item.get("question", "")).strip()
        if not _gradable(value, question):
            continue
        key = _unique_key(_clean_key(str(item.get("key", "")), number), facts)
        try:
            facts.append(
                Fact(
                    key=key,
                    label=str(item.get("label", "")).strip() or key,
                    value=value,
                    category=_category(item.get("category")),
                    question=question,
                    # Trust the image flag only if the text really lacks the value.
                    from_image=bool(item.get("from_image")) and not rendered.contains(value),
                )
            )
        except ValidationError:
            continue  # empty value or question: not a usable fact
    return tuple(facts)


def _gradable(value: str, question: str) -> bool:
    """Could an answer ever be graded right against this value? Not a bare mark ("-",
    "○"), not a sentence, and not a value its own question gives away."""
    if not _HAS_CONTENT.search(value) or len(value) > _MAX_VALUE_CHARS:
        return False
    return not TextIndex(question).contains(value)


def _clean_key(raw: str, number: int) -> str:
    key = _NOT_KEY_CHARS.sub("_", raw.strip().lower()).strip("_")[:_MAX_KEY_CHARS]
    return key or f"fact_{number}"


def _unique_key(key: str, facts: list[Fact]) -> str:
    taken = {fact.key for fact in facts}
    candidate, suffix = key, 2
    while candidate in taken:
        candidate = f"{key[: _MAX_KEY_CHARS - 4]}_{suffix}"
        suffix += 1
    return candidate


def _category(raw: object) -> FactCategory:
    try:
        return FactCategory(str(raw).strip().lower())
    except ValueError:
        return FactCategory.OTHER
