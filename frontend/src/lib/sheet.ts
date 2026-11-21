// 좁은 화면에서는 정답 항목 상세가 아래에서 올라오는 시트로 열린다.

/** 시트로 열리는 화면 폭인지 (detail.css의 1080px 경계와 같다). */
export const SHEET_QUERY = "(max-width: 1079.98px)";

type Box = Pick<HTMLElement, "getBoundingClientRect" | "scrollIntoView">;

/** 고른 줄이 시트에 가렸거나 화면 위로 벗어났으면 시트 위에 보이게 올린다. */
export function revealAboveSheet(row: Box | null | undefined, sheet: Box | null | undefined): void {
  if (!row || !sheet) return;
  const rect = row.getBoundingClientRect();
  if (rect.bottom > sheet.getBoundingClientRect().top || rect.top < 0) row.scrollIntoView?.({ block: "start" });
}
