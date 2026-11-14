// 결과 JSON에서 화면에 쓸 값을 뽑는 순수 함수들.
import type {
  AccuracyItem,
  AccuracyReport,
  AdoptionReport,
  Fact,
  FactCause,
  FactLocation,
  Severity,
  StaticFinding,
} from "../api/analysisResult";

export interface PooledAdoption {
  selected: number;
  trials: number;
  rate: number | null;
}

/** 질의별 채택률을 전체 시행 기준으로 합친다 (선택 수 합 / 시행 수 합). */
export function pooledAdoption(reports: readonly AdoptionReport[] | undefined): PooledAdoption {
  const list = reports ?? [];
  const selected = list.reduce((sum, report) => sum + report.selected, 0);
  const trials = list.reduce((sum, report) => sum + report.trials, 0);
  return { selected, trials, rate: trials > 0 ? selected / trials : null };
}

export function countBySeverity(
  findings: readonly StaticFinding[] | undefined,
): Record<Severity, number> {
  const counts: Record<Severity, number> = { critical: 0, warning: 0, info: 0 };
  for (const finding of findings ?? []) counts[finding.severity] += 1;
  return counts;
}

export interface FactRow {
  key: string;
  label: string;
  question: string;
  expected: string;
  fromImage: boolean;
  cause: FactCause | null;
  trials: readonly AccuracyItem[];
  correct: number;
}

/** 인지 정확도 항목을 정답 항목별로 묶는다. 이름·원인은 정답과 정적 검사에서 보충한다. */
export function factRows(
  report: AccuracyReport | null | undefined,
  facts: readonly Fact[] | undefined,
  locations: readonly FactLocation[] | undefined,
): FactRow[] {
  if (!report) return [];
  const factByKey = new Map((facts ?? []).map((fact) => [fact.key, fact]));
  const causeByKey = new Map((locations ?? []).map((loc) => [loc.fact_key, loc.cause]));
  const grouped = new Map<string, AccuracyItem[]>();
  for (const item of report.items ?? []) {
    grouped.set(item.fact_key, [...(grouped.get(item.fact_key) ?? []), item]);
  }
  return [...grouped.entries()].map(([key, items]) => {
    const first = items[0] as AccuracyItem;
    const fact = factByKey.get(key);
    const sorted = [...items].sort((a, b) => (a.trial ?? 0) - (b.trial ?? 0));
    return {
      key,
      label: fact?.label ?? key,
      question: first.question,
      expected: first.expected,
      fromImage: fact?.from_image ?? false,
      cause: first.cause ?? causeByKey.get(key) ?? null,
      trials: sorted,
      correct: items.filter((item) => item.correct).length,
    };
  });
}

/** 질의 문자열로 개선 후 채택률 보고를 찾는다. */
export function adoptionByQuery(
  reports: readonly AdoptionReport[] | undefined,
): Map<string, AdoptionReport> {
  return new Map((reports ?? []).map((report) => [report.query, report]));
}
