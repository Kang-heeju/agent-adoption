// 에이전트가 페이지를 받는 네 단계와, 단계 사이에서 정보가 사라지는 지점.
import type { FactCause, FactLocation, TextMetrics } from "../api/analysisResult";
import { ratio } from "./format";

export type StageId = "screen" | "raw" | "converted" | "agent";

type LocationFlag = "in_rendered_text" | "in_raw_text" | "in_full_conversion" | "in_webfetch";

export interface StageDef {
  id: StageId;
  label: string;
  short: string;
  hint: string;
  metric: keyof TextMetrics;
  found: LocationFlag;
}

export const STAGES: readonly StageDef[] = [
  {
    id: "screen",
    label: "브라우저 화면",
    short: "화면",
    hint: "사람이 보는 렌더링 글자",
    metric: "rendered_text_chars",
    found: "in_rendered_text",
  },
  {
    id: "raw",
    label: "원본 HTML",
    short: "원본",
    hint: "JavaScript 실행 전, 에이전트가 받는 응답",
    metric: "raw_text_chars",
    found: "in_raw_text",
  },
  {
    id: "converted",
    label: "마크다운 변환",
    short: "변환",
    hint: "본문을 마크다운으로 바꾼 뒤",
    metric: "converted_chars",
    found: "in_full_conversion",
  },
  {
    id: "agent",
    label: "에이전트가 읽는 글자",
    short: "에이전트",
    hint: "길이 제한을 적용한 뒤",
    metric: "webfetch_chars",
    found: "in_webfetch",
  },
];

export interface DropDef {
  after: StageId;
  reason: string;
  causes: readonly FactCause[];
}

/** 단계 사이에서 일어나는 일과, 거기서 사라지는 정답의 원인. */
export const DROPS: readonly DropDef[] = [
  { after: "screen", reason: "JavaScript를 실행하지 않고 원본 HTML만 받음", causes: ["blocked", "js_dependent"] },
  {
    after: "raw",
    reason: "본문만 뽑아 마크다운으로 변환 (이미지는 alt만 남음)",
    causes: ["image_only", "lost_in_conversion"],
  },
  { after: "converted", reason: "앞에서부터 정해진 길이만 남김", causes: ["truncated"] },
];

export interface FunnelStage extends StageDef {
  chars: number | null;
  /** 가장 긴 단계 대비 막대 길이 (0–1) */
  width: number;
  /** 브라우저 화면 대비 비율. 화면 글자 수가 없으면 null. */
  share: number | null;
}

export function funnelStages(metrics: TextMetrics | null | undefined): FunnelStage[] {
  if (!metrics) return [];
  const chars = STAGES.map((stage) => metrics[stage.metric] ?? null);
  const max = Math.max(1, ...chars.map((value) => value ?? 0));
  return STAGES.map((stage, i) => {
    const value = chars[i] ?? null;
    return {
      ...stage,
      chars: value,
      width: (value ?? 0) / max,
      share: ratio(value, metrics.rendered_text_chars),
    };
  });
}

/** 단계 뒤에서 줄어든(늘어난) 글자 수. 어느 한쪽이 없으면 null. */
export function dropDelta(stages: readonly FunnelStage[], after: StageId): number | null {
  const index = stages.findIndex((stage) => stage.id === after);
  const from = stages[index]?.chars;
  const to = stages[index + 1]?.chars;
  if (from === null || from === undefined || to === null || to === undefined) return null;
  return to - from;
}

/** 정답 값이 네 단계의 글자에 각각 들어 있는지. */
export function reachOf(location: FactLocation): boolean[] {
  return STAGES.map((stage) => location[stage.found]);
}
