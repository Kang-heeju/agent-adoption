import type { FactCause } from "../../../api/analysisResult";
import { groupByCause, type FactView } from "../../../lib/facts";
import { CAUSE_LABEL } from "../../../lib/labels";
import { ChoiceGroup, type ChoiceOption } from "../../ui/ChoiceGroup";

type Choice = FactCause | "all";

interface Props {
  views: readonly FactView[];
  cause: FactCause | null;
  onChange: (cause: FactCause | null) => void;
}

/** 원인으로 정답 항목을 고른다 (항목이 있는 원인만 보여준다). */
export function CauseFilter({ views, cause, onChange }: Props) {
  const options: ChoiceOption<Choice>[] = [
    { value: "all", label: "전체", count: views.length },
    ...groupByCause(views).map((group) => ({
      value: group.cause,
      label: CAUSE_LABEL[group.cause],
      count: group.facts.length,
    })),
  ];
  return (
    <ChoiceGroup
      label="원인"
      options={options}
      value={cause ?? "all"}
      onChange={(next) => onChange(next === "all" ? null : next)}
    />
  );
}
