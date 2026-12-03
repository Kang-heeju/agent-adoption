# 2026 가을 캡스톤: AI 에이전트 채택률 측정·개선 시스템

상품 상세페이지 URL을 넣으면 AI 에이전트가 그 페이지를 얼마나 정확히 읽고(인지 정확도) 추천하는지(채택률) 측정하고, 개선안을 적용한 사본으로 다시 측정해 효과를 보여주는 시스템.

- 전체 계획과 설계 결정: `docs/weekly-plan.md` (항상 이 문서를 기준으로 판단)
- 제안서: `캡스톤_주제제안서.pdf`

## 레포 구조

| 경로 | 내용 |
|---|---|
| `docs/` | 계획서(`weekly-plan.md`), 관련 연구 조사(`related-work.md`), 주간 보고(`weekly-report.md`: 작업을 마치면 계획서 주차 기준으로 해당 주차에 기록), 그림(`figures/`: `scripts/plot_main_results.py`로 생성) |
| `agent-adoption/` | 시스템 코드 (Python 패키지 `agent_adoption`) |
| `agent-adoption/schema/` | 결과 JSON 스키마 (Pydantic 모델에서 생성, 프론트와의 계약) |
| `agent-adoption/samples/` | 개발용 샘플 페이지 URL 목록과 검수한 정답(`dev_truth/`), 질의(`dev_queries/`) |
| `agent-adoption/eval/` | 평가셋 후보 판정(`candidates.csv`), 확정 평가셋(`eval_set.csv`), 정답(`truth/`)과 검수 시트, 검수한 질의(`queries/`, `query_sheet.csv`), 실제 AI 서비스 관찰(`observations/`), 본실험 페이지별 결과(`main_results.csv`: `scripts/export_main_results.py`로만 생성), 공개용 평가셋 목록(`public_eval_set.csv`: `scripts/export_public_eval_set.py`) |
| `frontend/` | 웹 화면 (React + TypeScript + Vite, bun). 결과 타입은 `schema/`에서 생성 |
| `agent-adoption/data/` | 수집한 페이지(제3자 저작물). gitignore이고 커밋하지 않는다 |

## 스택

- 백엔드: Python 3.12, uv, httpx, Playwright(Chromium), trafilatura, markdownify, Pydantic v2, Protego(robots.txt), Anthropic SDK(structured outputs), Claude Agent SDK(Max 구독 백엔드), Pillow, FastAPI + uvicorn(웹 API, 5주차)
- 프론트: React + TypeScript + Vite, 패키지 관리는 bun (`frontend/`, 6주차 초안, 7주차 디자인 개편: 색·표식의 뜻은 `frontend/README.md`의 "디자인 규칙"을 지킨다). 명령은 `frontend/`에서 `bun install`, `bun run dev`(`?demo=1`이면 백엔드 없이 예시 리포트), `bun run test`, `bun run typecheck`, `bun run build`

## 명령어 (`agent-adoption/`에서 실행)

```bash
uv sync                                   # 의존성 설치
uv run playwright install chromium        # 최초 1회
uv run pytest                             # 전체 테스트 + 커버리지는 아래
uv run pytest --cov --cov-report=term-missing
uv run pytest -m "not integration"        # 브라우저 없이 빠른 테스트만
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run agent-adoption collect <URL>       # 페이지 수집 + web fetch 결과 + robots.txt·llms.txt
uv run agent-adoption check <스냅샷 폴더> --truth samples/dev_truth   # 정적 검사 (무료)
uv run agent-adoption truth <스냅샷 폴더>     # 정답 추출 (기본 --backend max: Claude Code 로그인)
uv run agent-adoption accuracy <스냅샷 폴더>  # 인지 정확도 (--backend api면 ANTHROPIC_API_KEY)
uv run agent-adoption analyze <URL>       # 수집 → 정답 → 정적 검사 → 인지 정확도
uv run agent-adoption queries <스냅샷 폴더> --truth samples/dev_truth --queries samples/dev_queries  # 질의 생성
uv run agent-adoption arena <스냅샷 폴더> --queries samples/dev_queries   # 검색 결과 고정 (SERPAPI_API_KEY)
uv run agent-adoption adoption <스냅샷 폴더> --trials 6                   # 채택률
uv run agent-adoption improve <스냅샷 폴더> --truth samples/dev_truth     # 개선 사본 + 사실 불변 검사
uv run agent-adoption compare <스냅샷 폴더> --truth samples/dev_truth     # 원본·사본 같은 조건 재측정, McNemar
uv run agent-adoption run <URL>           # 5주차 단일 진입점: 수집 → … → 개선 → 재측정 → analysis.json
uv run agent-adoption effects <스냅샷 폴더> --truth samples/dev_truth     # 수정 유형별 효과 (인지 정확도)
uv run agent-adoption serve --port 8000   # 웹 API (FastAPI) + 빌드한 화면(frontend/dist가 있으면 /): POST /api/analyses, GET /api/analyses/{id}[/result|/trace]. 이 PC 밖에 열 때(--host)는 .env의 AGENT_ADOPTION_API_TOKEN(접근 코드) 필수
scripts/run_week7_checks.sh               # 7주차: 중급 모델 5개 + 수정 유형별 효과 + 표 (본실험 자료가 있는 PC에서만)
uv run python scripts/summarize_experiment.py   # comparison.json·effects.json → 표 (모델 호출 없음. 결과 파일이 없으면 eval/main_results.csv로)
uv run python scripts/plot_main_results.py      # eval/main_results.csv → docs/figures/main_results.svg
uv run python scripts/export_public_eval_set.py # 공개용 평가셋 목록 (URL·질의·정답) → eval/public_eval_set.csv
uv run python scripts/reanalyze_stats.py        # 본실험 재분석: 페이지·항목 단위 검정, Holm, 구간 (모델 호출 없음) → eval/stats_reanalysis.csv
uv run python scripts/grading_sensitivity.py    # 채점 기준 민감도: 답하지 못함 / 다른 표기로 답함 → eval/answered_but_wrong.csv
uv run python scripts/length_limit_sensitivity.py   # 길이 제한 민감도 → eval/length_limit.csv
MODEL=openai/gpt-6-luna TAG=gpt-luna scripts/run_model_check.sh   # 다른 회사 모델로 본실험 반복 (--backend openrouter, OPENROUTER_API_KEY)
uv run agent-adoption export-review --out review.csv   # 정답 검수 시트 (import-review로 반영)
uv run agent-adoption schema              # 결과 JSON 스키마 출력
```

## 핵심 설계 원칙 (계획서의 절대 규칙 요약)

1. **측정 입력은 web fetch 재현 결과**(원본 HTML → 마크다운 전체 변환 → 30,000자 제한, 2주차 확정). 렌더링 HTML·스크린샷은 진단과 정답 추출에만 쓴다.
2. **수정은 표현만.** 가격·스펙 등 사실 값은 바꾸지 않는다.
3. **평가셋은 시험용.** 개발·튜닝은 `samples/`의 개발용 페이지로 한다.
4. **수집한 페이지는 공개하지 않는다.** 수집 자료(`data/`)는 커밋하지 않는다.

## 코딩 규칙

- **불변성:** Pydantic 모델은 `frozen=True`, dataclass는 `frozen=True`. 기존 객체를 고치지 말고 새 객체를 반환한다.
- **작은 파일·함수:** 파일 400줄, 함수 50줄 이내를 목표로 한다. 모듈은 기능 단위로 나눈다.
- **에러 처리:** 외부 호출(HTTP, 브라우저)은 실패를 결과 객체의 `error` 필드로 기록하고, 한 단계가 실패해도 나머지 단계는 진행한다. 조용히 삼키지 않는다.
- **입력 검증:** URL은 `agent_adoption.urls.validate_url`을 거친다 (http/https만, 사설 IP 차단). 웹에서 받는 URL은 `net_guard.ensure_public_url`(DNS 조회 결과까지)도 거치고, 수집에 `guard`를 넘겨 리다이렉트까지 막고, 브라우저는 `browser_proxy`(검사 프록시)로만 연결한다. 브라우저 실행은 `browser_launch.launch_browser`를 거친다(설치된 Chrome + Chrome 샌드박스. 샌드박스 셸 안이나 조직 정책이 걸린 관리형 Chrome(리드 Mac, 자동화로 띄우면 몇 초 뒤 강제 종료)에서는 `AGENT_ADOPTION_BROWSER=chromium`).
- **테스트:** TDD. 외부 네트워크에 의존하는 테스트는 쓰지 않는다. HTTP는 `httpx.MockTransport`, 브라우저 테스트는 로컬 HTTP 서버 + `@pytest.mark.integration`. 커버리지 80% 이상.
- **비밀값:** API 키는 `agent-adoption/.env`(gitignore, 템플릿 `.env.example`) 또는 환경변수로만. 코드·커밋에 넣지 않고, `.env` 내용을 읽거나 출력하지 않는다(있는지만 확인). 모델 호출은 `measure/llm.py`의 `LlmClient`를 거치고(구현: `api` = `AnthropicLlm`, `max` = `measure/claude_code_llm.py`의 `ClaudeCodeLlm`, `openrouter` = `measure/openrouter_llm.py`의 `OpenRouterLlm`(다른 회사 모델 확인용), 기본은 `max`), 테스트는 `tests/unit/measure/fakes.py`의 가짜 모델을 쓴다.
- **문서:** 한국어로 쓴다. 마크다운에서 범위는 `4–5개`처럼 `–`로 쓴다 (`~`는 GitHub에서 취소선으로 렌더링됨).
- **커밋 메시지:** `<type>: <설명>` (feat, fix, refactor, docs, test, chore, perf, ci). 설명은 한국어.
