import type { ChecklistItem } from "../../../api/analysisResult";
import { PassMark } from "./Badges";

/** Lighthouse류 기본 점검: 에이전트가 받는 원본 HTML 기준. */
export function Checklist({ items }: { items: readonly ChecklistItem[] }) {
  if (items.length === 0) return <p className="not-measured">측정 안 됨</p>;
  return (
    <ul className="checklist">
      {items.map((item) => (
        <li key={item.code}>
          <PassMark passed={item.passed} />
          <span className="checklist-label">{item.label}</span>
          <span className="checklist-detail">{item.detail ?? ""}</span>
        </li>
      ))}
    </ul>
  );
}
