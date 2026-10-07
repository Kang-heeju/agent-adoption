"""What to fix, per kind of problem. Week 4 turns these into page edits."""

BLOCKED_AI_ONLY = (
    "WAF·봇 차단 설정에서 AI 에이전트 User-Agent(ChatGPT-User, Claude-User, Perplexity-User)를 "
    "허용하세요. 브라우저로는 열리므로 AI 에이전트만 막힌 상태입니다."
)
BLOCKED = "AI 에이전트의 요청에 상품 페이지가 정상 응답(200, HTML)하는지 서버 설정을 확인하세요."
JS_DEPENDENT = (
    "가격·옵션·스펙을 서버 렌더링(SSR)이나 정적 HTML로 원본에 포함하세요. "
    "JavaScript를 실행하지 않는 에이전트는 지금 이 정보를 보지 못합니다."
)
CONVERSION_LOSS = (
    "상품 정보를 본문 영역(<main>, <article>)의 일반 텍스트나 표로 두고, "
    "메뉴·추천 목록 같은 반복 영역과 구분하세요."
)
IMAGE_ONLY = "이미지 속 스펙·가격·배송 정보를 텍스트 표로 함께 제공하거나 이미지 alt에 적으세요."
TRUNCATED = (
    "가격·배송·주요 스펙을 페이지 앞쪽에 두고, 앞부분의 긴 메뉴·카테고리 목록을 줄이세요. "
    "에이전트는 앞에서부터 일정 길이만 읽습니다."
)
JSONLD_PRODUCT = (
    "schema.org Product JSON-LD를 원본 HTML에 넣고 name, offers.price, offers.priceCurrency를 "
    "채우세요. JavaScript로 삽입하면 에이전트는 보지 못합니다."
)
IMAGE_ALT = '상품 이미지마다 무엇을 보여주는지 alt로 설명하세요 (장식 이미지만 alt="").'
TITLE = "<title>에 상품명과 핵심 속성(브랜드, 모델, 용량 등)을 넣으세요."
META_DESCRIPTION = (
    '<meta name="description">에 상품 요약(가격대, 핵심 스펙, 배송)을 넣으세요. '
    "검색 결과의 요약문으로 쓰여 에이전트가 페이지를 열지 결정할 때 봅니다."
)
ROBOTS_AI = (
    "robots.txt에서 AI 검색·사용자 에이전트(OAI-SearchBot, ChatGPT-User, Claude-SearchBot, "
    "Claude-User, PerplexityBot, Perplexity-User)의 상품 페이지 접근을 허용하세요."
)
LLMS_TXT = (
    "사이트 루트에 llms.txt로 사이트 소개와 주요 페이지를 정리할 수 있습니다. "
    "아직 표준이 아니고 효과도 검증되지 않아 참고 항목입니다."
)
