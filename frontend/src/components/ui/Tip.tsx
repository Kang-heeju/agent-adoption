import { useId, type CSSProperties, type ReactNode } from "react";

interface Props {
  /** 말풍선 내용. 화면의 다른 글자나 표로도 읽을 수 있는 값만 넣는다. */
  tip: ReactNode;
  children?: ReactNode;
  className?: string;
  style?: CSSProperties;
  /** 키보드로 닿게 하고 싶은 차트 표식이면 이름을 준다 (role="img"). */
  label?: string;
  align?: "start" | "center" | "end";
}

/** 마우스를 올리거나 포커스하면 말풍선을 띄운다 (CSS만 사용). */
export function Tip({ tip, children, className, style, label, align = "center" }: Props) {
  const id = useId();
  const focusable = label !== undefined;
  return (
    <span
      className={className ? `tip-host ${className}` : "tip-host"}
      style={style}
      data-align={align}
      role={focusable ? "img" : undefined}
      aria-label={label}
      aria-describedby={focusable ? id : undefined}
      tabIndex={focusable ? 0 : undefined}
    >
      {children}
      <span role="tooltip" id={id} className="tip">
        {tip}
      </span>
    </span>
  );
}
