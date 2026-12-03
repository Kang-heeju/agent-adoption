import { formatDelta, formatPercent } from "../../../lib/format";
import { Icon } from "../../ui/Icon";

interface Props {
  before: number | null | undefined;
  after?: number | null | undefined;
  /** 개선 후 값이 있는 리포트인지 (없으면 원본 값만 표시) */
  compared: boolean;
}

function deltaTone(delta: string | null): string {
  if (delta === null) return "";
  if (delta.startsWith("+")) return "up";
  return delta.startsWith("-") ? "down" : "";
}

/** 원본 값, 비교가 있으면 "원본 → 개선 후 +n%p". */
export function BeforeAfter({ before, after, compared }: Props) {
  const unmeasured = (before === null || before === undefined) && (after === null || after === undefined);
  if (!compared || unmeasured) return <span className="shift">{formatPercent(before)}</span>;
  const delta = formatDelta(before, after);
  return (
    <span className="shift">
      <span className="shift-before">{formatPercent(before)}</span>
      <Icon name="arrowRight" className="shift-arrow" />
      <span className="sr-only">개선 후</span>
      <strong className="shift-after">{formatPercent(after)}</strong>
      {delta && <span className={`delta ${deltaTone(delta)}`}>{delta}</span>}
    </span>
  );
}
