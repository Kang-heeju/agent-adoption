// 16px 선 아이콘. 장식이므로 항상 aria-hidden이고, 뜻은 옆의 글자가 전한다.
const PATHS = {
  check: "M3.5 8.5l3 3 6-7",
  cross: "M4 4l8 8M12 4l-8 8",
  arrowRight: "M3 8h10M9 4l4 4-4 4",
  arrowDown: "M8 3v10M4 9l4 4 4-4",
  chevron: "M4 6l4 4 4-4",
  alert: "M8 2.5l6 10.5H2L8 2.5zM8 6.5v3.5M8 11.6v.4",
  info: "M8 14A6 6 0 108 2a6 6 0 000 12zM8 7.5V11M8 5v.4",
  image: "M2.5 3.5h11v9h-11zM2.5 10.5l3.2-3 2.6 2.4 1.9-1.7 3.3 3M10.2 6.2v.1",
  minus: "M4 8h8",
} as const;

export type IconName = keyof typeof PATHS;

interface Props {
  name: IconName;
  className?: string;
}

export function Icon({ name, className }: Props) {
  return (
    <svg
      className={className ? `icon ${className}` : "icon"}
      viewBox="0 0 16 16"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
