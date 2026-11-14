export interface ChoiceOption<T extends string> {
  value: T;
  label: string;
  count?: number;
}

interface Props<T extends string> {
  /** 무엇을 고르는지 (스크린 리더용, look이 chips면 화면에도 표시) */
  label: string;
  options: readonly ChoiceOption<T>[];
  value: T;
  onChange: (value: T) => void;
  /** segmented: 둘 중 하나를 고르는 스위치, chips: 필터 */
  look?: "segmented" | "chips";
}

/** 하나만 고르는 버튼 묶음 (전후 전환, 필터). */
export function ChoiceGroup<T extends string>({ label, options, value, onChange, look = "chips" }: Props<T>) {
  return (
    <div className={`choice choice-${look}`} role="group" aria-label={label}>
      {look === "chips" && (
        <span className="choice-label" aria-hidden="true">
          {label}
        </span>
      )}
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          className="choice-option"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
        >
          {option.label}
          {option.count !== undefined && <span className="choice-count">{option.count}</span>}
        </button>
      ))}
    </div>
  );
}
