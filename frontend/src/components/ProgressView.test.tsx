import { render, screen } from "@testing-library/react";
import { makeJob } from "../test/factories";
import { ProgressView, stepStates } from "./ProgressView";

const noop = () => undefined;

describe("stepStates", () => {
  it("현재 단계 앞은 지남, 뒤는 대기", () => {
    const states = stepStates(makeJob({ status: "running", step: "static_check" }));
    expect(states.slice(0, 4)).toEqual(["done", "done", "current", "pending"]);
  });

  it("대기 중이면 모두 대기, 완료면 모두 지남", () => {
    expect(new Set(stepStates(makeJob({ status: "queued" })))).toEqual(new Set(["pending"]));
    expect(new Set(stepStates(makeJob({ status: "done", step: "done" })))).toEqual(new Set(["done"]));
  });

  it("실패하면 마지막 단계에 실패 표시", () => {
    expect(stepStates(makeJob({ status: "failed", step: "truth" })).slice(0, 3)).toEqual(["done", "failed", "pending"]);
  });
});

describe("ProgressView", () => {
  it("진행 중 단계를 표시한다", () => {
    render(
      <ProgressView
        jobId="abc"
        job={makeJob({ status: "running", step: "baseline" })}
        pollError={null}
        resultError={null}
        loadingResult={false}
        onBack={noop}
      />,
    );
    expect(screen.getByText("분석 중")).toBeInTheDocument();
    const current = screen.getByText("원본 측정 (인지 정확도·채택률)").closest("li");
    expect(current).toHaveAttribute("aria-current", "step");
    expect(screen.getByRole("progressbar", { name: "끝난 단계" })).toHaveAttribute("aria-valuenow", "4");
    expect(screen.getByText("4/8 단계")).toBeInTheDocument();
  });

  it("실패하면 에러 메시지를 보여준다", () => {
    render(
      <ProgressView
        jobId="abc"
        job={makeJob({ status: "failed", step: "collect", error: "분석 중 오류가 발생했습니다 (OSError)." })}
        pollError={null}
        resultError={null}
        loadingResult={false}
        onBack={noop}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("분석 중 오류가 발생했습니다 (OSError).");
    expect(screen.getByText("여기서 실패")).toBeInTheDocument();
  });

  it("서버가 다시 시작되어 중단된 분석은 진행 중으로 보이지 않는다", () => {
    render(
      <ProgressView
        jobId="abc"
        job={makeJob({ status: "running", step: "baseline" })}
        pollError="서버가 다시 시작되어 이 분석이 중단됐습니다. 다시 시도해 주세요."
        interrupted
        resultError={null}
        loadingResult={false}
        onBack={noop}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("서버가 다시 시작되어 이 분석이 중단됐습니다.");
    expect(screen.getByText("중단됨")).toBeInTheDocument();
    expect(screen.getByText("여기서 중단")).toBeInTheDocument();
    expect(screen.queryByText("분석 중")).not.toBeInTheDocument();
    expect(screen.queryByText("진행 중")).not.toBeInTheDocument();
    expect(screen.getByText("원본 측정 (인지 정확도·채택률)").closest("li")).not.toHaveAttribute("aria-current");
  });
});
