import { describe, expect, it, vi } from "vitest";
import { revealAboveSheet } from "./sheet";

function box(top: number, bottom: number) {
  return { getBoundingClientRect: () => ({ top, bottom }) as DOMRect, scrollIntoView: vi.fn() };
}

describe("revealAboveSheet", () => {
  it("고른 줄이 시트에 가리면 시트 위로 올린다", () => {
    const row = box(500, 540);
    revealAboveSheet(row, box(320, 900));
    expect(row.scrollIntoView).toHaveBeenCalledWith({ block: "start" });
  });

  it("고른 줄이 탭 줄 위로 올라가 있어도 다시 보이게 한다", () => {
    const row = box(-40, 0);
    revealAboveSheet(row, box(320, 900));
    expect(row.scrollIntoView).toHaveBeenCalledWith({ block: "start" });
  });

  it("이미 시트 위에 보이면 움직이지 않는다", () => {
    const row = box(120, 160);
    revealAboveSheet(row, box(320, 900));
    expect(row.scrollIntoView).not.toHaveBeenCalled();
  });

  it("줄이나 시트가 없으면 아무것도 하지 않는다", () => {
    expect(() => revealAboveSheet(null, box(320, 900))).not.toThrow();
    expect(() => revealAboveSheet(box(500, 540), null)).not.toThrow();
  });
});
