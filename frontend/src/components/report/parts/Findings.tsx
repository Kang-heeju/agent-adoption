import { useState } from "react";
import type { Severity, StaticFinding } from "../../../api/analysisResult";
import { SEVERITY_LABEL, SEVERITY_ORDER, STAGE_LABEL } from "../../../lib/labels";
import { countBySeverity } from "../../../lib/summary";
import { ChoiceGroup, type ChoiceOption } from "../../ui/ChoiceGroup";
import { Icon } from "../../ui/Icon";
import { SeverityBadge } from "./Badges";

type SeverityFilter = Severity | "all";

interface Entry {
  id: string;
  finding: StaticFinding;
}

/** 심각한 것부터. 같은 심각도 안에서는 원래 순서. */
export function sortFindings(findings: readonly StaticFinding[]): Entry[] {
  return findings
    .map((finding, i) => ({ id: `${finding.code}-${i}`, finding }))
    .sort((a, b) => SEVERITY_ORDER.indexOf(a.finding.severity) - SEVERITY_ORDER.indexOf(b.finding.severity));
}

function FindingItem({ entry, open, onToggle }: { entry: Entry; open: boolean; onToggle: () => void }) {
  const { finding, id } = entry;
  const hasBody = Boolean(finding.evidence || finding.recommendation);
  return (
    <li className={`finding finding-${finding.severity}`}>
      <button
        type="button"
        className="finding-head"
        aria-expanded={open}
        aria-controls={`finding-${id}`}
        disabled={!hasBody}
        onClick={onToggle}
      >
        <SeverityBadge severity={finding.severity} />
        <span className="finding-stage">{STAGE_LABEL[finding.stage]}</span>
        <span className="finding-message">{finding.message}</span>
        {hasBody && <Icon name="chevron" className="finding-chevron" />}
      </button>
      {open && hasBody && (
        <dl className="finding-body" id={`finding-${id}`}>
          {finding.evidence && (
            <>
              <dt>근거</dt>
              <dd>{finding.evidence}</dd>
            </>
          )}
          {finding.recommendation && (
            <>
              <dt>처방</dt>
              <dd>{finding.recommendation}</dd>
            </>
          )}
        </dl>
      )}
    </li>
  );
}

/** 진단 목록: 심각도로 거르고, 항목을 눌러 근거와 처방을 펼친다. */
export function Findings({ findings }: { findings: readonly StaticFinding[] }) {
  const [filter, setFilter] = useState<SeverityFilter>("all");
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const entries = sortFindings(findings);
  const counts = countBySeverity(findings);
  const visible = entries.filter((entry) => filter === "all" || entry.finding.severity === filter);
  const allOpen = visible.length > 0 && visible.every((entry) => open.has(entry.id));

  const options: ChoiceOption<SeverityFilter>[] = [
    { value: "all", label: "전체", count: findings.length },
    ...SEVERITY_ORDER.filter((severity) => counts[severity] > 0).map((severity) => ({
      value: severity,
      label: SEVERITY_LABEL[severity],
      count: counts[severity],
    })),
  ];

  const toggle = (id: string) => {
    const next = new Set(open);
    if (!next.delete(id)) next.add(id);
    setOpen(next);
  };

  if (findings.length === 0) return <p>발견된 문제가 없습니다.</p>;
  return (
    <>
      <div className="filter-row">
        <ChoiceGroup label="심각도" options={options} value={filter} onChange={setFilter} />
        <button
          type="button"
          className="text-button"
          onClick={() => setOpen(allOpen ? new Set() : new Set(visible.map((entry) => entry.id)))}
        >
          {allOpen ? "모두 접기" : "모두 펼치기"}
        </button>
      </div>
      <ul className="findings">
        {visible.map((entry) => (
          <FindingItem key={entry.id} entry={entry} open={open.has(entry.id)} onToggle={() => toggle(entry.id)} />
        ))}
      </ul>
    </>
  );
}
