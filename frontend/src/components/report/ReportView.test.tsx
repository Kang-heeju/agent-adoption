import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AnalysisResult } from "../../api/types";
import demo from "../../fixtures/demoResult.json";
import { minimalResult } from "../../test/factories";
import { ReportView } from "./ReportView";

const demoResult = demo as AnalysisResult;

function region(name: string) {
  return screen.getByRole("region", { name });
}

function tab(name: string) {
  return screen.getByRole("tab", { name });
}

describe("ReportView (예시 결과)", () => {
  it("예시 데이터임을 표시하고 상품명을 제목으로 쓴다", () => {
    render(<ReportView result={demoResult} demo />);
    expect(screen.getByText(/예시 데이터/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("누리사운드 NS-200");
  });

  it("핵심 지표 줄에 전달 비율과 전후 값을 보여준다", () => {
    render(<ReportView result={demoResult} demo />);
    const kpis = within(screen.getByRole("list", { name: "핵심 지표" }));
    expect(kpis.getByRole("button", { name: /에이전트가 받는 글자 32%/ })).toBeInTheDocument(); // 3,980 / 12,480
    expect(kpis.getByRole("button", { name: /전달되는 정답 항목 4\/10/ })).toHaveTextContent("누락 6개");
    const accuracy = kpis.getByRole("button", { name: /인지 정확도/ });
    expect(accuracy).toHaveTextContent("35%");
    expect(accuracy).toHaveTextContent("95%");
    expect(accuracy).toHaveTextContent("+60%p");
    expect(kpis.getByRole("button", { name: /채택률/ })).toHaveTextContent("추천 1/12회");
  });

  it("개요 탭에서 측정 수치 표와 먼저 고칠 것을 보여준다", () => {
    render(<ReportView result={demoResult} demo />);
    expect(tab("개요")).toHaveAttribute("aria-selected", "true");
    const numbers = within(region("측정 수치"));
    expect(numbers.getByRole("row", { name: /^인지 정확도/ })).toHaveTextContent("7/20 (35%)19/20 (95%)p < 0.001");
    expect(numbers.getByRole("row", { name: /^채택/ })).toHaveTextContent("1/12 (8%)4/12 (33%)");
    const first = within(region("먼저 고칠 것"));
    expect(first.getAllByText("치명")).toHaveLength(3);
    expect(first.getByRole("button", { name: "진단 9개 모두 보기" })).toBeInTheDocument();
    expect(within(region("고친 뒤의 변화")).getByText("통과")).toBeInTheDocument();
  });

  it("탭을 누르거나 화살표 키로 옮기면 그 구역만 보인다", async () => {
    const user = userEvent.setup();
    render(<ReportView result={demoResult} demo />);
    await user.click(tab("채택률"));
    expect(tab("채택률")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel", { name: "채택률" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "먼저 고칠 것" })).not.toBeInTheDocument();

    await user.keyboard("{ArrowRight}");
    expect(tab("개선 효과")).toHaveAttribute("aria-selected", "true");
    expect(tab("개선 효과")).toHaveFocus();
    await user.keyboard("{ArrowRight}");
    expect(tab("개요")).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{End}");
    expect(region("사실 불변 검사")).toBeInTheDocument();
  });

  it("핵심 지표를 누르면 그 지표의 탭으로 간다", async () => {
    const user = userEvent.setup();
    render(<ReportView result={demoResult} demo />);
    await user.click(screen.getByRole("button", { name: /^인지 정확도/ }));
    expect(tab("인지 정확도")).toHaveAttribute("aria-selected", "true");
  });

  it("개요에서 원인을 누르면 정보 손실 탭이 그 원인을 강조한 채 열린다", async () => {
    const user = userEvent.setup();
    render(<ReportView result={demoResult} demo />);
    await user.click(within(region("정답 항목이 사라지는 곳")).getByRole("button", { name: /이미지 안에만 있음/ }));
    expect(tab("정보 손실")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("status")).toHaveTextContent("이미지 안에만 있음 2개 강조 중");
  });
});

describe("ReportView (측정이 빠진 결과)", () => {
  it("없는 값은 '측정 안 됨'으로, 건너뛴 단계와 차단은 알림으로 보여준다", () => {
    render(<ReportView result={minimalResult()} />);
    expect(screen.getByText("모델이 없어 정답 추출과 에이전트 측정을 건너뛰었습니다.")).toBeInTheDocument();
    expect(screen.getAllByText(/측정 안 됨/).length).toBeGreaterThanOrEqual(6);
    expect(within(region("측정 수치")).getByRole("row", { name: /^원본 응답/ })).toHaveTextContent(
      "차단: HTTP 403",
    );
  });

  it("여러 줄로 온 안내는 첫 줄과 항목별 사유 목록으로 나눠 보여준다", () => {
    const skipped = minimalResult();
    skipped.errors = [
      "적용할 수 있는 수정이 없어 재측정하지 않았습니다:\n핵심 정보를 앞으로: 해당하는 정답 항목이 없습니다.\nProduct JSON-LD: 상품 JSON-LD가 이미 있습니다.",
    ];
    render(<ReportView result={skipped} />);
    const alert = screen.getByText("건너뛰거나 실패한 단계").closest("div") as HTMLElement;
    const reasons = within(within(alert).getAllByRole("list")[1] as HTMLElement).getAllByRole("listitem");
    expect(reasons.map((item) => item.textContent)).toEqual([
      "핵심 정보를 앞으로: 해당하는 정답 항목이 없습니다.",
      "Product JSON-LD: 상품 JSON-LD가 이미 있습니다.",
    ]);
  });

  it("페이지 제목이 비어 있으면 쇼핑몰 주소를 제목으로 쓴다", () => {
    const untitled = minimalResult();
    untitled.snapshot.rendered = { title: "  ", status_code: 200 };
    render(<ReportView result={untitled} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("shop.example.com");
  });

  it("브라우저도 오류 페이지를 받았으면 그 페이지의 제목 대신 쇼핑몰 주소를 제목으로 쓴다", () => {
    const refused = minimalResult();
    refused.snapshot.rendered = { title: "Access Denied", status_code: 403 };
    render(<ReportView result={refused} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("shop.example.com");
    expect(screen.queryByText("Access Denied")).not.toBeInTheDocument();
  });

  it("브라우저가 정상 페이지를 받았으면 그 제목을 쓴다", () => {
    const blockedForAgent = minimalResult();
    blockedForAgent.snapshot.rendered = { title: "무가당 두유 190mL", status_code: 200 };
    render(<ReportView result={blockedForAgent} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("무가당 두유 190mL");
  });

  it("비교가 없으면 전후 전환을 숨기고 개선 효과는 측정 안 됨으로 둔다", async () => {
    const user = userEvent.setup();
    render(<ReportView result={minimalResult()} />);
    for (const name of ["정보 손실", "인지 정확도", "채택률", "개선 효과"]) {
      await user.click(tab(name));
      expect(screen.getAllByText(/측정 안 됨/).length).toBeGreaterThan(0);
      expect(screen.queryByRole("group", { name: "측정 보기" })).not.toBeInTheDocument();
    }
    expect(screen.getByText("측정 안 됨: 개선 사본을 만들어 다시 재지 않았습니다")).toBeInTheDocument();
  });
});
