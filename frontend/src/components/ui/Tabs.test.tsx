import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { Tabs } from "./Tabs";

const ITEMS = [
  { id: "a", label: "하나" },
  { id: "b", label: "둘" },
  { id: "c", label: "셋" },
] as const;

function Harness() {
  const [active, setActive] = useState<"a" | "b" | "c">("a");
  return <Tabs label="시험" idPrefix="t" items={ITEMS} active={active} onChange={setActive} />;
}

describe("Tabs", () => {
  it("선택한 탭만 Tab 순서에 들어가고 패널과 이어진다", () => {
    render(<Harness />);
    expect(screen.getByRole("tab", { name: "하나" })).toHaveAttribute("tabindex", "0");
    expect(screen.getByRole("tab", { name: "둘" })).toHaveAttribute("tabindex", "-1");
    expect(screen.getByRole("tab", { name: "하나" })).toHaveAttribute("aria-controls", "t-panel-a");
  });

  it("화살표·Home·End로 옮기고 양 끝에서 돌아간다", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("tab", { name: "하나" }));
    await user.keyboard("{ArrowLeft}");
    expect(screen.getByRole("tab", { name: "셋" })).toHaveFocus();
    expect(screen.getByRole("tab", { name: "셋" })).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{Home}");
    expect(screen.getByRole("tab", { name: "하나" })).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{End}{ArrowRight}");
    expect(screen.getByRole("tab", { name: "하나" })).toHaveFocus();
  });
});
