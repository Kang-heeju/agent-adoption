# AI 에이전트 채택률 측정·개선 시스템

2026 가을 캡스톤. 상품 상세페이지 URL을 넣으면 AI 에이전트가 그 페이지를 얼마나 정확히 읽고(인지 정확도) 추천하는지(채택률) 측정하고, 개선안을 적용한 사본으로 다시 측정해 효과를 보여준다.

Lighthouse 같은 점검 도구는 점검표까지만 본다. 이 시스템은 실제 에이전트의 행동으로 재고, 고친 뒤 같은 조건으로 다시 재서 효과를 수치로 보여준다.

![리포트 화면](docs/screenshots/ui-redesign-20261121/3_정보_손실.png)

## 하는 일

| 단계 | 내용 | 모델 호출 |
|---|---|---|
| 1. 정적 검사 | 에이전트가 페이지를 받는 단계(요청 → JS 미실행 → 마크다운 변환 → 길이 제한)마다 정보가 사라지는 지점을 찾는다 | 없음 |
| 2. 에이전트 측정 | 인지 정확도(web fetch로 받은 글만 보고 가격·배송·스펙을 맞히는지), 채택률(실제 검색 결과에 끼워 넣었을 때 이 상품을 추천하는지) | 있음 |
| 3. 개선과 재측정 | 사실 값은 그대로 두고 표현만 고친 사본을 만들어 같은 조건으로 다시 잰다 (McNemar 검정) | 있음 |

본실험(평가셋 19개 × 수정 전후 × 30회, Haiku 5.5)에서 인지 정확도는 56% → 93%(16개 페이지 유의), 채택률은 75% → 84%(3개 페이지 유의. 질의가 정답 가격과 어긋난 지그재그를 빼면 79% → 89%)였다. 수정 후는 실제 사이트가 아니라 수집해 둔 사본에 수정을 적용해 잰 값이다. 자세한 결과와 한계는 [주간 보고](docs/weekly-report.md) 6주차에 있다.

## 레포 구조

| 경로 | 내용 |
|---|---|
| [`agent-adoption/`](agent-adoption/README.md) | 시스템 코드 (Python 패키지, CLI, 웹 API). 평가셋·정답·질의는 `eval/`, 개발용 샘플은 `samples/` |
| [`frontend/`](frontend/README.md) | 웹 화면 (React + TypeScript + Vite) |
| [`docs/weekly-plan.md`](docs/weekly-plan.md) | 전체 계획과 설계 결정 |
| [`docs/weekly-report.md`](docs/weekly-report.md) | 주차별 한 일·결과·이슈 |

수집한 페이지(`agent-adoption/data/`)는 제3자 저작물이라 공개하지 않는다. 공개하는 것은 URL 목록, 질의, 정답, 결과 수치뿐이다.

## 설치

필요한 것: Python 3.12, [uv](https://docs.astral.sh/uv/), [bun](https://bun.sh/), Chrome(또는 Playwright 번들 Chromium).

```bash
# 백엔드
cd agent-adoption
uv sync
uv run playwright install chromium        # 최초 1회
cp .env.example .env                      # SERPAPI_API_KEY 등을 채운다 (채택률 측정에 필요)

# 프론트
cd ../frontend
bun install
```

모델 호출은 기본이 Claude Code 로그인(`--backend max`)이고, API 키로 돌리려면 `.env`에 `ANTHROPIC_API_KEY`를 넣고 `--backend api`를 준다.

## 실행

```bash
# 화면 없이 한 번에: 수집 → 정답 → 정적 검사 → 측정 → 개선 → 재측정
cd agent-adoption
uv run agent-adoption run https://shop.example.com/products/123

# 웹 화면으로: 화면을 빌드해 두면 서버 하나가 화면과 API를 같이 연다
cd frontend && bun run build
cd ../agent-adoption && uv run agent-adoption serve --port 8000    # http://127.0.0.1:8000
```

- 백엔드 없이 화면만 보려면 `cd frontend && bun run dev` 후 `http://localhost:5173/?demo=1` (가짜 상품의 예시 리포트).
- 다른 PC에서 접속하게 열 때(`--host 0.0.0.0`)는 `.env`에 `AGENT_ADOPTION_API_TOKEN`(접근 코드)을 정해야 서버가 뜬다. 분석은 유료 모델 호출이라 코드 없이 열지 않는다.
- 서버에 올릴 때의 설정은 [`deploy/`](deploy/)에 있다(11/22 Azure VM에 쓴 그대로): `agent-adoption.service`는 서버를 127.0.0.1:8000에만 띄우는 systemd 서비스이고, `Caddyfile`은 그 앞에서 HTTPS(443)를 받아 넘기며 압축·캐시·보안 헤더를 붙인다. 프록시 뒤에서는 서버가 127.0.0.1만 들어 "접근 코드 없이는 뜨지 않는" 검사가 걸리지 않으므로, `.env`에 `AGENT_ADOPTION_API_TOKEN`이 있는지 직접 확인한다(코드 없는 `POST /api/analyses`가 401이어야 한다).
- 명령어 전체와 설정은 [`agent-adoption/README.md`](agent-adoption/README.md), 화면 구조는 [`frontend/README.md`](frontend/README.md)에 있다.

## 확인

```bash
cd agent-adoption && uv run pytest -m "not integration" && uv run ruff check . && uv run mypy
cd frontend && bun run test && bun run typecheck && bun run build
```
