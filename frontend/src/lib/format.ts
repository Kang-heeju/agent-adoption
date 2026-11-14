export const NOT_MEASURED = "측정 안 됨";

type Maybe<T> = T | null | undefined;

/** 0–1 비율을 정수 퍼센트로. 값이 없으면 "측정 안 됨". */
export function formatPercent(rate: Maybe<number>): string {
  if (rate === null || rate === undefined || Number.isNaN(rate)) return NOT_MEASURED;
  return `${Math.round(rate * 100)}%`;
}

export function formatChars(chars: Maybe<number>): string {
  if (chars === null || chars === undefined) return NOT_MEASURED;
  return `${chars.toLocaleString("ko-KR")}자`;
}

export function formatCount(count: number, total: number): string {
  return `${count}/${total}`;
}

/** a / b. b가 없거나 0이면 null. */
export function ratio(numerator: Maybe<number>, denominator: Maybe<number>): number | null {
  if (numerator === null || numerator === undefined) return null;
  if (!denominator) return null;
  return numerator / denominator;
}

export function formatPValue(p: Maybe<number>): string {
  if (p === null || p === undefined) return NOT_MEASURED;
  return p < 0.001 ? "< 0.001" : p.toFixed(3);
}

export function formatDateTime(iso: Maybe<string>): string {
  if (!iso) return "-";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("ko-KR", { timeZone: "Asia/Seoul", hour12: false });
}

/** 퍼센트포인트 차이 (+12%p). 둘 중 하나라도 없으면 null. */
export function formatDelta(before: Maybe<number>, after: Maybe<number>): string | null {
  if (before === null || before === undefined || after === null || after === undefined) return null;
  const points = Math.round((after - before) * 100);
  return `${points > 0 ? "+" : ""}${points}%p`;
}

/** 글자 수 변화 (−7,170자, +232자). 값이 없으면 null. */
export function formatCharDelta(delta: Maybe<number>): string | null {
  if (delta === null || delta === undefined) return null;
  if (delta === 0) return "변화 없음";
  return `${delta > 0 ? "+" : "−"}${Math.abs(delta).toLocaleString("ko-KR")}자`;
}

/** 신뢰구간 (3%–56%). 한쪽이라도 없으면 null. */
export function formatInterval(low: Maybe<number>, high: Maybe<number>): string | null {
  if (low === null || low === undefined || high === null || high === undefined) return null;
  return `${formatPercent(low)}–${formatPercent(high)}`;
}

/** 0–1 비율을 CSS 퍼센트 문자열로 (범위를 벗어나면 잘라낸다). */
export function toCssPercent(rate: number): string {
  return `${Math.min(100, Math.max(0, rate * 100))}%`;
}

/** 문장 안에 쓰는 p값 (p = 0.004, p < 0.001). */
export function formatPText(p: Maybe<number>): string {
  if (p === null || p === undefined) return `p ${NOT_MEASURED}`;
  return p < 0.001 ? "p < 0.001" : `p = ${p.toFixed(3)}`;
}
