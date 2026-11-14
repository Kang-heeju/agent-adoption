// 채택률 측정(질의별 시행)을 화면에 쓸 모양으로 바꾼다.
import type { AdoptionReport, AdoptionTrial } from "../api/analysisResult";
import type { AnalysisResult } from "../api/types";
import type { Variant } from "./facts";
import { adoptionByQuery } from "./summary";

/** 시행 하나의 결과: 추천함 > 열어 봤지만 추천하지 않음 > 열어 보지 않음 */
export type TrialState = "adopted" | "visited" | "skipped";

export const TRIAL_STATE_LABEL: Record<TrialState, string> = {
  adopted: "이 상품을 추천",
  visited: "열어 봤지만 추천하지 않음",
  skipped: "열어 보지 않음",
};

export function trialState(run: AdoptionTrial): TrialState {
  if (run.adopted) return "adopted";
  return run.visited ? "visited" : "skipped";
}

export interface QueryView {
  query: string;
  before: AdoptionReport;
  after: AdoptionReport | null;
}

export function queryViews(result: AnalysisResult): QueryView[] {
  const afterByQuery = adoptionByQuery(result.comparison?.after.adoption);
  return (result.baseline?.adoption ?? []).map((before) => ({
    query: before.query,
    before,
    after: afterByQuery.get(before.query) ?? null,
  }));
}

export function reportOf(view: QueryView, variant: Variant): AdoptionReport | null {
  return variant === "after" ? view.after : view.before;
}

export interface PooledVisit {
  visited: number;
  trials: number;
  rate: number | null;
}

export function pooledVisit(reports: readonly AdoptionReport[] | undefined): PooledVisit {
  const list = reports ?? [];
  const visited = list.reduce((sum, report) => sum + report.visited, 0);
  const trials = list.reduce((sum, report) => sum + report.trials, 0);
  return { visited, trials, rate: trials > 0 ? visited / trials : null };
}

/** URL을 "호스트/경로"로 줄인다. 해석할 수 없으면 그대로. */
export function shortUrl(url: string): string {
  try {
    const parsed = new URL(url);
    const path = parsed.pathname === "/" ? "" : parsed.pathname;
    return `${parsed.hostname}${path}`;
  } catch {
    return url;
  }
}

/** 쿼리·끝 슬래시 차이를 무시하고 같은 페이지인지 본다. */
export function isSamePage(a: string, b: string): boolean {
  return shortUrl(a).replace(/\/$/, "") === shortUrl(b).replace(/\/$/, "");
}
