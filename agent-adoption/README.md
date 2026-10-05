# agent-adoption

상품 상세페이지 URL을 넣으면 **AI 에이전트가 그 페이지에서 실제로 무엇을 받아 읽는지** 재현하고, 사람이 보는 화면과 비교할 수 있게 수집하는 도구. 전체 계획은 [`../docs/weekly-plan.md`](../docs/weekly-plan.md).

1주차 범위: 수집기 + web fetch 재현 + 결과 JSON 스키마. 정적 검사, 인지 정확도, 채택률 측정은 2주차부터 이 결과 위에 붙인다.

## 설치

```bash
cd agent-adoption
uv sync
uv run playwright install chromium   # 최초 1회
```

## 사용법

```bash
# URL 하나 또는 여러 개
uv run agent-adoption collect https://www.kurly.com/goods/1002081088

# URL 목록 파일 (URL 열이 있는 CSV·TSV, 또는 한 줄에 URL 하나)
uv run agent-adoption collect --urls-file samples/dev_pages.csv

# 결과 JSON 스키마 출력 (schema/analysis_result.schema.json과 같음)
uv run agent-adoption schema
```

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `--out DIR` | `data/snapshots` | 저장 폴더 (gitignore 대상) |
| `--profile` | `chatgpt-user` | 원본 GET에 쓸 User-Agent: `chatgpt-user`, `claude-user`, `browser` |
| `--mode` | `main_content` | web fetch 변환 방식: `main_content`(본문 추출), `full`(페이지 전체) |
| `--max-chars N` | `30000` | web fetch 결과 길이 제한 |
| `--no-render` | 꺼짐 | 브라우저 렌더링·스크린샷 생략 (원본 GET과 web fetch만) |
| `--settle-ms N` | `1000` | 스크롤을 끝낸 뒤 기다리는 시간 |

URL이 잘못됐으면(http/https가 아님, 형식 오류, 로컬·내부망 주소) 그 URL만 건너뛰고 나머지를 수집한 뒤 종료 코드 1로 끝난다. `#/product/1` 같은 fragment는 유지한다. 서버 요청에는 실리지 않지만 해시 라우팅 SPA의 브라우저 화면에는 필요하기 때문이다.

출력 예:

```
[2/3] https://www.kurly.com/goods/1002081088
  원본 HTML  : HTTP 200 · 122,217 bytes · 103ms · UA chatgpt-user
  렌더링     : HTTP 200 · 화면 텍스트 5,837자 · 스크린샷 저장
  web fetch  : 본문 추출 · 마크다운 3,439자
  저장 위치  : data/snapshots/www.kurly.com-ec60736cb6/20261005T100058Z
```

차단·오류 응답(예: HTTP 403)이면 web fetch 줄 끝에 `측정 제외 (차단·오류 응답)`가 붙는다. 파일은 진단용으로 남지만 측정 입력으로 쓰지 않는다(`PageSnapshot.has_agent_view`).

## 무엇을 어떻게 수집하나

URL 하나에 대해 두 경로를 동시에 실행한다.

```
            ┌─ ① 원본 GET (AI User-Agent, JS 실행 없음) ─→ raw.html ─→ ③ web fetch 재현 ─→ webfetch.md
URL ─ 검증 ─┤                                                          (측정 입력)
            └─ ② 브라우저 렌더링 (Playwright Chromium) ─→ rendered.html, rendered.txt, screenshot.jpg
                                                          (진단·정답 추출용)
```

1. **원본 GET:** ChatGPT-User 등 AI 에이전트가 공개한 User-Agent로 HTTP GET. 리다이렉트는 최대 5회까지 한 단계씩 따라가며 대상마다 URL 검증을 다시 해서 내부망으로 가는 리다이렉트를 막고, 리다이렉트 응답 본문은 받지 않는다. 시간 제한 20초는 리다이렉트를 포함한 전체 다운로드에 걸리고, 본문은 10MB에서 자른다. 문자셋은 BOM → 응답 헤더 → `<meta>` → UTF-8 순서로 정한다. **봇 차단 감지:** 응답 코드(401·403·429 등)와 Cloudflare 차단 헤더는 그것만으로 판정하고, 챌린지 페이지 제목·스크립트는 화면 글자가 적은 페이지(1,000자 미만)에서만 신호로 본다.
2. **브라우저 렌더링:** 실제 브라우저로 열고 페이지 끝까지 단계적으로 스크롤해 지연 로딩 영역까지 불러온 뒤 HTML, 화면 텍스트, 전체 페이지 스크린샷(JPEG, 높이 20,000px 상한)을 저장한다. 바닥에 닿으면 1.5초 동안 페이지가 길어지는지 보고, 길어지면 계속 내려간다. 스크롤 한도(800px × 60회)에 먼저 걸리면 `scrolled_to_bottom: false`로 기록한다. 시간 제한 90초는 이동·스크롤·캡처 전체에 걸린다.
3. **web fetch 재현:** 원본 HTML → 본문 추출(trafilatura) → 마크다운 → 길이 제한. 본문 추출 결과가 200자 미만이면 페이지 전체 변환(markdownify)으로 대체한다. `<script>` 안의 데이터(JSON-LD 등)와 이미지 속 글자는 이 과정에서 사라지고, JS 없이 보이는 `<noscript>` 내용은 남긴다.

각 단계의 실패는 예외로 멈추지 않고 결과의 `error` 필드에 기록한다. 브라우저가 수집 도중 죽거나, 마크다운 변환기가 실패해도 나머지 단계와 다음 URL은 계속 진행한다. 차단·실패한 페이지도 "에이전트가 아무것도 못 받았다"는 결과로 저장된다.

### 알려진 한계

- **재현은 근사치다.** 질의와 무관한 고정 규칙으로 변환하고 길이를 문자 수로 자른다. 실제 도구는 토큰 기준으로 자르거나 질의와 관련된 부분을 고르기도 한다. `--profile`은 User-Agent만 바꾼다. 2주차에 개발용 샘플로 설정을 정할 때 이 차이를 함께 본다.
- **원본과 렌더링의 언어 조건이 다르다.** 원본 GET은 `Accept-Language`를 보내지 않고, 브라우저는 `ko-KR`이다. 언어별로 다른 내용을 주는 사이트에서는 차이를 JS 의존으로 오해할 수 있다.
- **`raw.html`은 UTF-8로 다시 저장한다.** 원래 문자셋은 `snapshot.json`의 `raw.encoding`에 남는다. EUC-KR 페이지는 파일 안의 `<meta charset>`과 실제 인코딩이 달라질 수 있다.
- **내부망 차단은 URL에 적힌 주소와 원본 GET의 리다이렉트까지만 막는다.** DNS 조회 결과, 브라우저의 하위 요청, 압축 해제 크기 제한은 웹에서 URL을 받는 5주차 API 전에 추가한다.

## 저장 구조

```
data/snapshots/<호스트>-<URL 해시>/<수집 시각 UTC>/
├── raw.html        # ① 에이전트가 받은 원본
├── webfetch.md     # ③ 에이전트가 읽는 마크다운 (측정 입력)
├── rendered.html   # ② 사람이 보는 페이지
├── rendered.txt    # ② 화면에 보이는 텍스트
├── screenshot.jpg  # ② 전체 페이지 스크린샷
└── snapshot.json   # 위 파일 목록과 각 단계 결과 (PageSnapshot)
```

`snapshot.json`과 이후 분석 결과의 형식은 [`schema/analysis_result.schema.json`](schema/analysis_result.schema.json)에 있다. Pydantic 모델(`src/agent_adoption/models/`)에서 생성하며, 모델과 파일이 어긋나면 테스트가 실패한다. 모델을 고친 뒤에는 `uv run agent-adoption schema > schema/analysis_result.schema.json`으로 다시 만든다.

**`data/`는 커밋하지 않는다.** 수집한 페이지는 제3자 저작물이다.

## 개발용 샘플 페이지

[`samples/dev_pages.csv`](samples/dev_pages.csv)의 3개(무신사 패션, 마켓컬리 식품, 롯데하이마트 가전). 개발과 튜닝은 이 페이지로 하고, 평가셋 20개는 시험에만 쓴다(계획서 규칙 6). 팀원이 모은 25개 중 같은 페이지가 있으면 평가셋에서 뺀다.

2026-10-05 수집 결과, 기본 설정(본문 추출)에서 세 페이지 모두 사람에게 보이는 핵심 정보 일부가 web fetch 결과에 없었다. 원인이 서로 달라 진단 기능을 개발하기에 좋다.

| 페이지 | 빠진 정보 | 원인 (계획서의 진단 단계) | 전체 변환(`--mode full`)으로 바꾸면 |
|---|---|---|---|
| 무신사 티셔츠 | 품번, 사이즈표, 소재 | JS로 그려져 원본 HTML에 없음 (JS 의존) | 그대로 없음 |
| 컬리 두유 | 판매가 16,990원 | 원본 HTML에 있지만 본문 추출이 버림 (변환 손실) | 남음 (15,230자) |
| 하이마트 스피커 | 스펙 표 (블루투스 5.3, 출력 10W) | 원본 HTML에 있지만 본문 추출이 버림 (변환 손실) | 남지만 30,000자 제한에 걸려 잘림 |

변환 방식과 길이 제한이 측정 결과를 크게 바꾸므로, 2주차에 개발용 샘플로 비교해 `--mode`, `--max-chars`, 대체 기준(200자)을 정한다. 참고로 쿠팡 상품 페이지는 AI User-Agent와 헤드리스 브라우저 모두 HTTP 403(Akamai)으로 차단돼 측정할 수 없었다.

## 개발

```bash
uv run pytest                                  # 전체 테스트 (브라우저 통합 테스트 포함)
uv run pytest -m "not integration"             # 브라우저 없이 빠른 테스트
uv run pytest --cov --cov-report=term-missing  # 커버리지 (80% 미만이면 실패)
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

테스트는 외부 네트워크에 의존하지 않는다. HTTP는 `httpx.MockTransport`로, 브라우저 테스트는 `tests/fixtures/`의 페이지(JS로 가격 삽입, SPA 껍데기, 지연 로딩, 늦게 길어지는 페이지, 타이머를 망가뜨린 페이지, 깊은 중첩 등)를 로컬 HTTP 서버로 띄워 확인한다.

| 모듈 | 역할 |
|---|---|
| `urls.py` | URL 검증 (http/https만, 로컬·내부망 차단), 저장 폴더 키 |
| `config.py` | User-Agent 프로필, 수집·렌더링·변환 설정 (모두 불변) |
| `raw_fetch.py`, `charsets.py`, `blocking.py` | 원본 GET(리다이렉트 검사, 전체 시간 제한, 크기 제한), 문자셋 판별, 봇 차단 감지 |
| `renderer.py` | Playwright 렌더링, 자동 스크롤, 스크린샷, 전체 시간 제한 |
| `webfetch.py` | 본문 추출 → 마크다운 → 길이 제한 |
| `collector.py`, `store.py` | 단계 조합, 디스크 저장·불러오기 |
| `cli.py`, `cli_output.py`, `url_files.py` | 명령줄 도구 |
| `models/` | 결과 JSON 스키마 (수집 결과 + 2주차 이후 분석 결과 자리) |
