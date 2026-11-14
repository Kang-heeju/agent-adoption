# 프론트엔드 (React + TypeScript + Vite)

상품 페이지 URL을 넣어 분석을 시작하고, 진행 상태를 보고, 결과 리포트를 읽는 웹 화면(6주차 초안)입니다.

## 실행

```bash
cd frontend
bun install                 # 최초 1회
bun run dev                 # http://localhost:5173
```

- 개발 서버는 `/api` 요청을 백엔드(`http://127.0.0.1:8000`)로 넘깁니다. 백엔드는 따로 띄웁니다: `cd agent-adoption && uv run agent-adoption serve --port 8000`. 다른 주소면 `API_TARGET=http://127.0.0.1:9000 bun run dev`.
- 백엔드 없이 화면만 보려면 `http://localhost:5173/?demo=1` (가짜 상품 `src/fixtures/demoResult.json`).
- 분석 작업은 `?job=<작업 id>` 주소로 다시 열 수 있습니다(백엔드를 다시 시작하면 작업 목록은 사라짐).

## 화면

| 화면 | 내용 |
|---|---|
| 입력 (`SubmitPage`) | URL 입력, 예시 리포트 링크, 예시 글자 수 깔때기 |
| 진행 (`ProgressView`) | 단계별 진행 상태 (2초마다 폴링) |
| 리포트 (`components/report/`) | 진단 대시보드: 핵심 지표 줄 + 탭 5개 + 정답 항목 상세 패널 |

리포트의 탭과 상호작용:

- **개요:** 한 줄 진단, 글자가 줄어드는 과정, 정답이 사라지는 원인(누르면 정보 손실 탭이 그 원인을 강조한 채 열림), 먼저 고칠 것, 고친 뒤의 변화
- **정보 손실:** 단계별 글자 수 깔때기(단계 사이에서 사라지는 정답을 누르면 아래 표에서 강조), 정답 항목 추적 표(항목을 누르면 상세 패널), 진단과 처방(심각도 필터, 펼치기), 기본 점검
- **인지 정확도 · 채택률:** `원본 | 개선 후` 전환으로 같은 차트를 바꿔 보기, 원인 필터, 시행을 눌러 에이전트의 경로 보기
- **개선 효과:** 사실 불변 검사, 적용한 수정(겨냥한 정답 항목을 누르면 상세), 전후 검정
- 핵심 지표를 누르면 해당 탭으로 이동하고, 탭은 좌우 화살표·Home·End로 옮길 수 있습니다. 상세 패널은 Esc로 닫습니다.

값이 없는 측정(채택률이나 개선 비교가 없는 결과)은 "측정 안 됨"으로 표시합니다.

## 구조

| 경로 | 내용 |
|---|---|
| `src/lib/` | 결과 JSON을 화면용 값으로 바꾸는 순수 함수 (`pipeline` 단계·깔때기, `facts` 정답 항목, `adoption`, `verdict`, `format`, `labels`) |
| `src/components/report/tabs/` | 탭 하나씩 |
| `src/components/report/charts/` | 깔때기, 정답 항목 추적, 비율 막대, 전후 점(dumbbell). 차트 라이브러리 없이 HTML/CSS로 그립니다 |
| `src/components/report/parts/` | 구역, 배지, 필터, 시행 점 등 작은 조각 |
| `src/components/ui/` | 탭, 선택 버튼 묶음, 말풍선, 아이콘 |
| `src/styles/` | 토큰(`tokens.css`: 라이트·다크 색)과 영역별 스타일 |

글꼴은 IBM Plex Sans KR(`@fontsource/ibm-plex-sans-kr`)을 번들에 넣어 오프라인에서도 같게 보입니다.

## 확인

```bash
bun run test        # Vitest + Testing Library
bun run typecheck   # tsc
bun run build       # 타입 체크 + 프로덕션 빌드 (dist/)
```

## 결과 JSON 타입

`src/api/analysisResult.ts`는 `agent-adoption/schema/analysis_result.schema.json`에서 생성한 파일입니다. 스키마가 바뀌면 `bun run gen:types`로 다시 만들고, 예시 결과가 스키마를 만족하는지는 `src/fixtures/demoResult.test.ts`가 검사합니다.
