// 정답 항목 하나에 대해 흩어진 정보(정답, 위치, 전후 채점, 수정)를 한데 모은다.
import type {
  AccuracyItem,
  AppliedFix,
  FactCategory,
  FactCause,
  StaticFinding,
} from "../api/analysisResult";
import type { AnalysisResult } from "../api/types";
import { CAUSE_ORDER, CAUSE_PRESCRIPTION } from "./labels";
import { reachOf } from "./pipeline";
import { factRows, type FactRow } from "./summary";

export type Variant = "before" | "after";

export interface TrialScore {
  trials: readonly AccuracyItem[];
  correct: number;
  total: number;
}

export interface FactView {
  key: string;
  label: string;
  category: FactCategory | null;
  question: string | null;
  expected: string | null;
  fromImage: boolean;
  cause: FactCause | null;
  /** 네 단계(화면·원본·변환·에이전트)의 글자에 값이 있는지. 위치 정보가 없으면 null. */
  reach: readonly boolean[] | null;
  before: TrialScore | null;
  after: TrialScore | null;
  fixes: readonly AppliedFix[];
}

function toScore(row: FactRow | undefined): TrialScore | null {
  return row ? { trials: row.trials, correct: row.correct, total: row.trials.length } : null;
}

function orderedKeys(...groups: readonly (readonly string[])[]): string[] {
  return [...new Set(groups.flat())];
}

export function factViews(result: AnalysisResult): FactView[] {
  const facts = result.ground_truth?.facts ?? [];
  const locations = result.static_check?.fact_locations ?? [];
  const fixes = result.comparison?.improvement.fixes ?? [];
  const beforeRows = factRows(result.baseline?.accuracy, facts, locations);
  const afterRows = factRows(result.comparison?.after.accuracy, facts, locations);
  const factByKey = new Map(facts.map((fact) => [fact.key, fact]));
  const locationByKey = new Map(locations.map((loc) => [loc.fact_key, loc]));
  const beforeByKey = new Map(beforeRows.map((row) => [row.key, row]));
  const afterByKey = new Map(afterRows.map((row) => [row.key, row]));
  const keys = orderedKeys(
    facts.map((fact) => fact.key),
    locations.map((loc) => loc.fact_key),
    beforeRows.map((row) => row.key),
    afterRows.map((row) => row.key),
  );

  return keys.map((key) => {
    const fact = factByKey.get(key);
    const location = locationByKey.get(key);
    const row = beforeByKey.get(key) ?? afterByKey.get(key);
    return {
      key,
      label: fact?.label ?? key,
      category: fact?.category ?? null,
      question: fact?.question ?? row?.question ?? null,
      expected: fact?.value ?? row?.expected ?? null,
      fromImage: fact?.from_image ?? false,
      cause: location?.cause ?? row?.cause ?? null,
      reach: location ? reachOf(location) : null,
      before: toScore(beforeByKey.get(key)),
      after: toScore(afterByKey.get(key)),
      fixes: fixes.filter((fix) => (fix.fact_keys ?? []).includes(key)),
    };
  });
}

export interface CauseCount {
  cause: FactCause;
  facts: readonly FactView[];
}

/** 원인별 정답 항목 (정해진 순서, 항목이 있는 원인만). */
export function groupByCause(views: readonly FactView[]): CauseCount[] {
  return CAUSE_ORDER.map((cause) => ({ cause, facts: views.filter((view) => view.cause === cause) })).filter(
    (group) => group.facts.length > 0,
  );
}

export interface DeliveryCount {
  delivered: number;
  located: number;
}

/** 위치를 확인한 정답 항목 중 에이전트에게 전달되는 수. */
export function deliveryCount(views: readonly FactView[]): DeliveryCount {
  const located = views.filter((view) => view.cause !== null);
  return { delivered: located.filter((view) => view.cause === "delivered").length, located: located.length };
}

export interface CauseAccuracy {
  cause: FactCause;
  correct: number;
  total: number;
  rate: number | null;
}

/** 원인별 정답률: 전달된 항목은 맞히고 사라진 항목은 틀리는지를 보여준다. */
export function accuracyByCause(views: readonly FactView[], variant: Variant): CauseAccuracy[] {
  return groupByCause(views)
    .map(({ cause, facts }) => {
      const scores = facts.map((fact) => fact[variant]).filter((score) => score !== null);
      const correct = scores.reduce((sum, score) => sum + score.correct, 0);
      const total = scores.reduce((sum, score) => sum + score.total, 0);
      return { cause, correct, total, rate: total > 0 ? correct / total : null };
    })
    .filter((row) => row.total > 0);
}

/** 원인에 맞는 처방: 같은 원인의 진단(facts_<원인>)에 적힌 처방을 먼저 쓴다. */
export function prescriptionFor(
  cause: FactCause | null,
  findings: readonly StaticFinding[] | undefined,
): string | null {
  if (!cause) return null;
  const finding = (findings ?? []).find((item) => item.code === `facts_${cause}`);
  return finding?.recommendation ?? CAUSE_PRESCRIPTION[cause];
}

/** 시행에서 나온 답을 중복 없이 (답을 못 한 시행은 null). */
export function distinctAnswers(score: TrialScore | null): (string | null)[] {
  if (!score) return [];
  return [...new Set(score.trials.map((trial) => trial.answered ?? null))];
}
