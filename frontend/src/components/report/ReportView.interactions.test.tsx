// 탭 안의 상호작용: 깔때기 강조, 항목 상세, 필터, 전후 전환, 시행 경로.
import { render, screen, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import type { AnalysisResult } from "../../api/types";
import demo from "../../fixtures/demoResult.json";
import { ReportView } from "./ReportView";

const demoResult = demo as AnalysisResult;

async function openTab(name: string): Promise<UserEvent> {
  const user = userEvent.setup();
  render(<ReportView result={demoResult} demo />);
  await user.click(screen.getByRole("tab", { name }));
  return user;
}

function region(name: string) {
  return within(screen.getByRole("region", { name }));
}

function factRow(name: string): HTMLElement {
  const row = screen.getByRole("button", { name }).closest("tr");
  if (!row) throw new Error(`${name} 행이 없습니다`);
  return row;
}

describe("정보 손실 탭", () => {
  it("단계별 글자 수와 단계 사이에서 사라지는 정답을 보여준다", async () => {
    await openTab("정보 손실");
    const funnel = region("정보가 사라지는 지점");
    expect(funnel.getByRole("img", { name: "브라우저 화면 12,480자, 화면의 100%" })).toBeInTheDocument();
    expect(funnel.getByRole("img", { name: "에이전트가 읽는 글자 3,980자, 화면의 32%" })).toBeInTheDocument();
    expect(funnel.getByText("−7,170자")).toBeInTheDocument();
    expect(funnel.getByRole("button", { name: /JS로만 표시: 정답 2개/ })).toHaveTextContent("판매가, 정가");
    expect(funnel.getByRole("button", { name: /변환 중 손실: 정답 1개/ })).toHaveTextContent("보증 기간");
  });

  it("깔때기에서 사라지는 정답을 누르면 그 항목만 강조하고, 다시 누르면 푼다", async () => {
    const user = await openTab("정보 손실");
    const loss = screen.getByRole("button", { name: /JS로만 표시: 정답 2개/ });
    await user.click(loss);
    expect(loss).toHaveAttribute("aria-pressed", "true");
    expect(factRow("판매가")).toHaveAttribute("data-dimmed", "false");
    expect(factRow("정가")).toHaveAttribute("data-dimmed", "false");
    expect(factRow("상품명")).toHaveAttribute("data-dimmed", "true");
    expect(screen.getByRole("status")).toHaveTextContent("JS로만 표시 2개 강조 중");
    expect(region("정답 항목 추적").getByRole("button", { name: /^JS로만 표시/ })).toHaveAttribute("aria-pressed", "true");

    await user.click(loss);
    expect(factRow("상품명")).toHaveAttribute("data-dimmed", "false");
  });

  it("정답 항목을 누르면 상세 패널이 열리고 Esc로 닫으면 포커스가 돌아온다", async () => {
    const user = await openTab("정보 손실");
    const opener = screen.getByRole("button", { name: "판매가" });
    await user.click(opener);

    const panel = screen.getByRole("complementary", { name: "판매가 상세" });
    expect(panel).toHaveFocus();
    const detail = within(panel);
    expect(detail.getByText("이 상품의 현재 판매가는?")).toBeInTheDocument();
    expect(detail.getAllByText("89,000원")).toHaveLength(3); // 정답, 개선 후 시행 2회의 답
    expect(detail.getByText("JS로만 표시")).toBeInTheDocument();
    expect(detail.getByText(/서버 렌더링\(SSR\)이나 정적 HTML로 원본에 포함하세요/)).toBeInTheDocument();
    expect(detail.getByText("2회 중 0회 맞힘")).toBeInTheDocument();
    expect(detail.getByText("2회 중 2회 맞힘")).toBeInTheDocument();
    expect(detail.getByText("숨은 정보를 텍스트로")).toBeInTheDocument();
    expect(opener).toHaveAttribute("aria-expanded", "true");

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("complementary")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  it("진단을 심각도로 거르고, 항목을 펼쳐 근거와 처방을 본다", async () => {
    const user = await openTab("정보 손실");
    const findings = region("진단과 처방");
    expect(findings.getAllByRole("listitem")).toHaveLength(9);
    expect(findings.queryByText("처방")).not.toBeInTheDocument();

    await user.click(within(findings.getByRole("group", { name: "심각도" })).getByRole("button", { name: /경고/ }));
    expect(findings.getAllByRole("listitem")).toHaveLength(3);

    const item = findings.getByRole("button", { name: /이미지 alt: 상품 이미지 12개 중 9개에 alt 없음/ });
    await user.click(item);
    expect(item).toHaveAttribute("aria-expanded", "true");
    expect(findings.getByText("처방")).toBeInTheDocument();

    await user.click(findings.getByRole("button", { name: "모두 펼치기" }));
    expect(findings.getAllByText("처방")).toHaveLength(3);
    expect(region("기본 점검").getByText("판단 안 함")).toBeInTheDocument();
  });
});

describe("인지 정확도 탭", () => {
  it("전후 전환으로 같은 표를 원본과 개선 후로 바꿔 본다", async () => {
    const user = await openTab("인지 정확도");
    const summary = region("인지 정확도");
    expect(summary.getByText("35%")).toBeInTheDocument();
    expect(summary.getByText("질문 20개 중 7개 맞힘")).toBeInTheDocument();
    expect(summary.getByText("개선 후 95% (+60%p)")).toBeInTheDocument();
    expect(within(factRow("판매가")).getByText("답 못 함")).toBeInTheDocument();

    const toggle = within(screen.getByRole("group", { name: "측정 보기" }));
    expect(toggle.getByRole("button", { name: "원본" })).toHaveAttribute("aria-pressed", "true");
    await user.click(toggle.getByRole("button", { name: "개선 후" }));

    expect(toggle.getByRole("button", { name: "개선 후" })).toHaveAttribute("aria-pressed", "true");
    expect(summary.getByText("95%")).toBeInTheDocument();
    expect(summary.getByText("질문 20개 중 19개 맞힘")).toBeInTheDocument();
    expect(summary.getByText("원본 35% (+60%p)")).toBeInTheDocument();
    expect(within(factRow("판매가")).getAllByText("89,000원")).toHaveLength(2); // 정답과 에이전트 답
  });

  it("원인과 '틀린 답이 있는 항목만'으로 표를 거른다", async () => {
    const user = await openTab("인지 정확도");
    const facts = region("항목별 답");
    expect(facts.getAllByRole("row")).toHaveLength(11); // 머리글 + 10개
    await user.click(facts.getByRole("checkbox", { name: "틀린 답이 있는 항목만" }));
    expect(facts.getAllByRole("row")).toHaveLength(8); // 무게(1/2) 포함 7개
    await user.click(facts.getByRole("button", { name: /^전달됨/ }));
    expect(facts.getAllByRole("row")).toHaveLength(2);
    expect(facts.getByRole("button", { name: "무게" })).toBeInTheDocument();
  });

  it("원인별 정답률에서 원인을 누르면 같은 필터가 걸린다", async () => {
    const user = await openTab("인지 정확도");
    await user.click(region("인지 정확도").getByRole("button", { name: "이미지 안에만 있음" }));
    expect(region("항목별 답").getAllByRole("row")).toHaveLength(3);
  });
});

describe("채택률 탭", () => {
  it("질의별 채택률을 보여주고, 시행을 누르면 에이전트의 경로가 열린다", async () => {
    const user = await openTab("채택률");
    expect(region("채택률").getByText("8%")).toBeInTheDocument(); // 1/12
    const query = region("10만원 이하 방수 블루투스 스피커 추천해줘");
    expect(query.getByText("17%")).toBeInTheDocument();
    expect(query.getByText(/1\/6, 95% 신뢰구간 3%–56%/)).toBeInTheDocument();

    const trial = query.getByRole("button", { name: "시행 3: 이 상품을 추천" });
    await user.click(trial);
    expect(trial).toHaveAttribute("aria-pressed", "true");
    expect(query.getByText("검색 결과 5번째")).toBeInTheDocument();
    expect(query.getAllByText("이 페이지")).toHaveLength(2); // 열어 본 목록과 추천
    expect(query.getByText("방수 등급(IPX7)과 무료배송이 조건에 맞음")).toBeInTheDocument();
  });

  it("전후 전환으로 개선 후 채택률을 본다", async () => {
    const user = await openTab("채택률");
    await user.click(within(screen.getByRole("group", { name: "측정 보기" })).getByRole("button", { name: "개선 후" }));
    expect(region("채택률").getByText("33%")).toBeInTheDocument(); // 4/12
    expect(region("10만원 이하 방수 블루투스 스피커 추천해줘").getByText("50%")).toBeInTheDocument();
  });
});

describe("개선 효과 탭", () => {
  it("사실 불변 검사, 적용한 수정, 전후 검정을 보여준다", async () => {
    await openTab("개선 효과");
    expect(region("사실 불변 검사").getByText("통과")).toBeInTheDocument();
    const fixes = region("적용한 수정");
    expect(fixes.getByText("Product JSON-LD")).toBeInTheDocument();
    expect(fixes.getByText("meta description이 이미 있습니다.")).toBeInTheDocument();
    const tests = region("같은 조건으로 다시 잰 결과");
    expect(tests.getByText(/p < 0\.001/)).toBeInTheDocument();
    expect(tests.getByText(/p = 0\.500/)).toBeInTheDocument();
    expect(tests.getByText("유의한 차이")).toBeInTheDocument();
    expect(tests.getByText(/좋아짐 12, 나빠짐 0/)).toBeInTheDocument();
  });

  it("수정이 겨냥한 정답 항목을 누르면 상세가 열린다", async () => {
    const user = await openTab("개선 효과");
    await user.click(screen.getByRole("button", { name: /색상 옵션 0\/2 → 1\/2/ }));
    const panel = within(screen.getByRole("complementary", { name: "색상 옵션 상세" }));
    expect(panel.getByText("길이 제한으로 잘림")).toBeInTheDocument();
    expect(panel.getByText("핵심 정보를 앞으로")).toBeInTheDocument();
    await user.click(panel.getByRole("button", { name: "상세 닫기" }));
    expect(screen.queryByRole("complementary")).not.toBeInTheDocument();
  });
});
