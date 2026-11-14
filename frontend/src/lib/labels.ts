// 백엔드 열거값의 화면 표시 이름.
import type { FactCategory, FactCause, FixType, Severity, Stage } from "../api/analysisResult";
import type { JobStatus } from "../api/types";

/** 파이프라인 단계 순서 (agent_adoption/pipeline.py의 STEPS). */
export const PIPELINE_STEPS = [
  { key: "collect", label: "페이지 수집" },
  { key: "truth", label: "정답 추출" },
  { key: "static_check", label: "정적 검사" },
  { key: "competition", label: "검색 결과 준비" },
  { key: "baseline", label: "원본 측정 (인지 정확도·채택률)" },
  { key: "improve", label: "개선 사본 만들기" },
  { key: "remeasure", label: "개선 사본 재측정" },
  { key: "done", label: "결과 정리" },
] as const;

export const JOB_STATUS_LABEL: Record<JobStatus, string> = {
  queued: "대기 중",
  running: "분석 중",
  done: "완료",
  failed: "실패",
};

export const SEVERITY_LABEL: Record<Severity, string> = {
  critical: "치명",
  warning: "경고",
  info: "참고",
};

export const SEVERITY_ORDER: readonly Severity[] = ["critical", "warning", "info"];

export const STAGE_LABEL: Record<Stage, string> = {
  blocked: "요청 차단",
  js_dependent: "JS 의존",
  lost_in_conversion: "변환 손실",
  truncated: "길이 제한",
  interpretation: "해석",
  lighthouse_like: "기본 점검",
};

export const CAUSE_LABEL: Record<FactCause, string> = {
  delivered: "전달됨",
  blocked: "요청 차단",
  js_dependent: "JS로만 표시",
  lost_in_conversion: "변환 중 손실",
  truncated: "길이 제한으로 잘림",
  image_only: "이미지 안에만 있음",
  not_found: "찾지 못함 (표기 차이 가능)",
};

export const CATEGORY_LABEL: Record<FactCategory, string> = {
  name: "상품명",
  price: "가격",
  shipping: "배송",
  option: "옵션",
  spec: "스펙",
  other: "기타",
};

export const FIX_TYPE_LABEL: Record<FixType, string> = {
  text_for_hidden: "숨은 정보를 텍스트로",
  front_load: "핵심 정보를 앞으로",
  llm_summary: "상품 요약 문장",
  product_jsonld: "Product JSON-LD",
  meta_description: "meta description",
};

export const METRIC_LABEL: Record<string, string> = {
  accuracy: "인지 정확도",
  adoption: "채택률",
};

/** 원인을 보여주는 순서: 전달된 것, 그다음 정보가 사라지는 단계 순. */
export const CAUSE_ORDER: readonly FactCause[] = [
  "delivered",
  "blocked",
  "js_dependent",
  "image_only",
  "lost_in_conversion",
  "truncated",
  "not_found",
];

export const CAUSE_EXPLAIN: Record<FactCause, string> = {
  delivered: "값이 에이전트가 읽는 글자 안에 그대로 들어 있습니다.",
  blocked: "에이전트의 요청이 차단되어 페이지를 받지 못했습니다.",
  js_dependent:
    "브라우저 화면에는 보이지만 원본 HTML 글자에는 없습니다. JavaScript가 나중에 그려 넣는 값이라 에이전트는 보지 못합니다.",
  lost_in_conversion: "원본 HTML에는 있지만 본문 추출과 마크다운 변환을 거치며 빠졌습니다.",
  truncated: "변환 결과에는 있지만 길이 제한 뒤쪽에 있어 잘렸습니다.",
  image_only: "이미지 안에만 적혀 있어 어느 단계에서도 글자로 존재하지 않습니다.",
  not_found: "어느 단계의 글자에서도 값을 찾지 못했습니다. 화면 표기가 정답과 달라서일 수 있습니다.",
};

/** 진단에 같은 원인의 처방이 없을 때 쓰는 기본 처방 (계획서의 원인 분류표). */
export const CAUSE_PRESCRIPTION: Record<FactCause, string | null> = {
  delivered: null,
  blocked: "robots.txt와 방화벽에서 AI 에이전트의 요청을 허용하세요.",
  js_dependent: "서버 렌더링이나 정적 HTML로 원본에 값을 넣으세요.",
  lost_in_conversion: "본문 영역 안에 일반 텍스트나 표로 적으세요.",
  truncated: "값을 페이지 앞쪽으로 옮기고 앞부분의 긴 메뉴를 줄이세요.",
  image_only: "이미지 속 정보를 텍스트 표나 alt로 함께 제공하세요.",
  not_found: "화면에 적힌 표기와 정답을 맞춰 확인하세요.",
};
