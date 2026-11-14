import { formatPercent, toCssPercent } from "../../../lib/format";
import { Tip } from "../../ui/Tip";

interface Props {
  label: string;
  before: number | null | undefined;
  after: number | null | undefined;
}

function hasValue(value: number | null | undefined): value is number {
  return value !== null && value !== undefined;
}

/** 0–100% 축 위의 원본(옅은 점) → 개선 후(진한 점). */
export function Dumbbell({ label, before, after }: Props) {
  const both = hasValue(before) && hasValue(after);
  return (
    <span
      className="dumbbell"
      role="img"
      aria-label={`${label}: 원본 ${formatPercent(before)}, 개선 후 ${formatPercent(after)}`}
    >
      <span className="dumbbell-axis" />
      {both && (
        <span
          className="dumbbell-link"
          style={{ left: toCssPercent(Math.min(before, after)), width: toCssPercent(Math.abs(after - before)) }}
        />
      )}
      {hasValue(before) && (
        <Tip className="dumbbell-dot dumbbell-before" style={{ left: toCssPercent(before) }} tip={`원본 ${formatPercent(before)}`} />
      )}
      {hasValue(after) && (
        <Tip className="dumbbell-dot dumbbell-after" style={{ left: toCssPercent(after) }} tip={`개선 후 ${formatPercent(after)}`} />
      )}
    </span>
  );
}

/** 막대 차트 위에 놓는 0·50·100% 눈금. */
export function PercentAxis() {
  return (
    <span className="percent-axis" aria-hidden="true">
      <span>0%</span>
      <span>50%</span>
      <span>100%</span>
    </span>
  );
}
