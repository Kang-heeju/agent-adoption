import type { FactCause, Severity } from "../../../api/analysisResult";
import { CAUSE_LABEL, SEVERITY_LABEL } from "../../../lib/labels";
import { Icon, type IconName } from "../../ui/Icon";

const SEVERITY_ICON: Record<Severity, IconName> = {
  critical: "alert",
  warning: "alert",
  info: "info",
};

/** 심각도: 색만으로 전하지 않도록 아이콘과 글자를 함께 쓴다. */
export function SeverityBadge({ severity, count }: { severity: Severity; count?: number }) {
  return (
    <span className={`badge sev-${severity}`}>
      <Icon name={SEVERITY_ICON[severity]} />
      {SEVERITY_LABEL[severity]}
      {count !== undefined && <span className="badge-count">{count}</span>}
    </span>
  );
}

/** 원인 표시: 전달된 항목은 검은 네모, 사라진 항목은 빗금 네모. */
export function CauseTag({ cause }: { cause: FactCause | null }) {
  if (!cause) return <span className="not-measured">확인 안 됨</span>;
  return (
    <span className={cause === "delivered" ? "cause cause-delivered" : "cause cause-lost"}>
      <span className="cause-dot" aria-hidden="true" />
      {CAUSE_LABEL[cause]}
    </span>
  );
}

function passLabel(passed: boolean | null): string {
  if (passed === null) return "판단 안 함";
  return passed ? "통과" : "미통과";
}

const PASS_ICON: Record<string, IconName> = { true: "check", false: "cross", null: "minus" };

export function PassMark({ passed }: { passed: boolean | null }) {
  return (
    <span className={`badge pass-${String(passed)}`}>
      <Icon name={PASS_ICON[String(passed)] ?? "minus"} />
      {passLabel(passed)}
    </span>
  );
}
