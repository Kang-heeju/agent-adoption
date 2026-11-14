import type { Variant } from "../../../lib/facts";
import { ChoiceGroup, type ChoiceOption } from "../../ui/ChoiceGroup";
import type { ReportUi } from "../reportUi";

const OPTIONS: readonly ChoiceOption<Variant>[] = [
  { value: "before", label: "원본" },
  { value: "after", label: "개선 후" },
];

export const VARIANT_LABEL: Record<Variant, string> = { before: "원본", after: "개선 후" };

export function otherVariant(variant: Variant): Variant {
  return variant === "before" ? "after" : "before";
}

/** 같은 차트를 원본과 개선 후 측정으로 바꿔 본다. 비교가 없는 결과에서는 나타나지 않는다. */
export function VariantToggle({ ui }: { ui: ReportUi }) {
  if (!ui.compared) return null;
  return <ChoiceGroup look="segmented" label="측정 보기" options={OPTIONS} value={ui.variant} onChange={ui.setVariant} />;
}
