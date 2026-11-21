import { formatPercent, toCssPercent } from "../../../lib/format";
import { Tip } from "../../ui/Tip";

interface Props {
  /** 무엇의 비율인지 (말풍선과 스크린 리더용) */
  label: string;
  rate: number | null | undefined;
  /** 비교 기준 값 (다른 쪽 측정). 가는 눈금으로 표시한다. */
  reference?: number | null;
  referenceLabel?: string;
  /** 95% 신뢰구간 */
  low?: number | null;
  high?: number | null;
  /** 버튼 안처럼 포커스를 받을 수 없는 자리에서는 막대만 그린다. */
  plain?: boolean;
}

function hasValue(value: number | null | undefined): value is number {
  return value !== null && value !== undefined;
}

/** 0–100% 막대 하나. 빈 부분은 옅은 바탕으로 둔다 (빗금은 "사라진 정보"에만 쓴다). */
export function RateMeter({ label, rate, reference, referenceLabel, low, high, plain = false }: Props) {
  const interval = hasValue(low) && hasValue(high);
  const summary = [
    `${label} ${formatPercent(rate)}`,
    interval ? `95% 신뢰구간 ${formatPercent(low)}–${formatPercent(high)}` : null,
    hasValue(reference) ? `${referenceLabel ?? "비교"} ${formatPercent(reference)}` : null,
  ].filter((part) => part !== null);

  const bar = (
    <span className="meter" aria-hidden={plain || undefined}>
      {hasValue(rate) && <span className="meter-fill" style={{ width: toCssPercent(rate) }} />}
      {interval && (
        <span className="meter-ci" style={{ left: toCssPercent(low), width: toCssPercent(high - low) }} />
      )}
      {hasValue(reference) && <span className="meter-ref" style={{ left: toCssPercent(reference) }} />}
    </span>
  );
  if (plain) return bar;
  return (
    <Tip className="meter-host" label={summary.join(", ")} tip={summary.map((line) => <span key={line}>{line}</span>)}>
      {bar}
    </Tip>
  );
}
