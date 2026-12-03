// 개요 탭 맨 위의 측정 수치 표: 문장 없이 개수·비율·p값만.
import type { AccuracyReport, PairedTest, RawFetchResult } from "../api/analysisResult";
import type { AnalysisResult } from "../api/types";
import { deliveryCount, type FactView } from "./facts";
import { formatChars, formatPercent, formatPText, ratio } from "./format";
import { pooledAdoption, type PooledAdoption } from "./summary";

export interface NumberRow {
  label: string;
  before: string;
  /** 개선 사본으로 다시 잰 값 (다시 재지 않은 항목은 null) */
  after: string | null;
  /** 전후 McNemar p값 (검정이 없으면 null) */
  test: string | null;
}

type Maybe<T> = T | null | undefined;

const row = (label: string, before: string, after: string | null = null, test: string | null = null): NumberRow => ({
  label,
  before,
  after,
  test,
});

function countText(correct: number, total: number, rate: Maybe<number>): string {
  return `${correct}/${total} (${formatPercent(rate)})`;
}

function responseText(raw: RawFetchResult): string {
  const status = raw.status_code ? `HTTP ${raw.status_code}` : null;
  // 사유에 상태 코드가 이미 들어 있으면("접근 거부 응답 (HTTP 403)") 앞의 상태 코드는 겹치므로 뺀다.
  const reason = raw.block_reason ?? "";
  if (raw.blocked && status && reason.includes(status)) return `차단: ${reason}`;
  if (raw.blocked) return `${status ?? "응답 없음"} · 차단${reason ? ` (${reason})` : ""}`;
  if (raw.error) return `${status ? `${status} · ` : ""}실패 (${raw.error})`;
  const bytes = raw.body_bytes ?? null;
  return bytes === null ? (status ?? "응답 없음") : `${status ?? "응답"} · ${bytes.toLocaleString("ko-KR")}바이트`;
}

function charsRow(result: AnalysisResult): NumberRow | null {
  const metrics = result.static_check?.metrics;
  if (!metrics || metrics.webfetch_chars === null || metrics.webfetch_chars === undefined) return null;
  const share = ratio(metrics.webfetch_chars, metrics.rendered_text_chars);
  if (share === null) return row("받는 글자", formatChars(metrics.webfetch_chars));
  const received = metrics.webfetch_chars.toLocaleString("ko-KR");
  return row("받는 글자 / 화면 글자", `${received} / ${formatChars(metrics.rendered_text_chars)} (${formatPercent(share)})`);
}

function accuracyText(report: Maybe<AccuracyReport>): string | null {
  if (!report || report.accuracy === null || report.accuracy === undefined) return null;
  const items = report.items ?? [];
  return countText(items.filter((item) => item.correct).length, items.length, report.accuracy);
}

function adoptionText(pooled: PooledAdoption): string | null {
  return pooled.rate === null ? null : countText(pooled.selected, pooled.trials, pooled.rate);
}

function testText(tests: readonly PairedTest[], metric: PairedTest["metric"]): string | null {
  const found = tests.filter((test) => test.metric === metric);
  return found.length === 0 ? null : found.map((test) => formatPText(test.p_value)).join(", ");
}

export function overviewNumbers(result: AnalysisResult, views: readonly FactView[]): NumberRow[] {
  const comparison = result.comparison;
  const tests = comparison?.tests ?? [];
  const rows: (NumberRow | null)[] = [row("원본 응답", responseText(result.snapshot.raw)), charsRow(result)];

  const { delivered, located } = deliveryCount(views);
  if (located > 0) rows.push(row("전달되는 정답", `${delivered}/${located}`));

  const accuracy = accuracyText(result.baseline?.accuracy);
  if (accuracy) {
    rows.push(row("인지 정확도", accuracy, accuracyText(comparison?.after.accuracy), testText(tests, "accuracy")));
  }
  const adoption = adoptionText(pooledAdoption(result.baseline?.adoption));
  if (adoption) {
    const after = comparison ? adoptionText(pooledAdoption(comparison.after.adoption)) : null;
    rows.push(row("채택", adoption, after, testText(tests, "adoption")));
  }
  return rows.filter((item) => item !== null);
}
