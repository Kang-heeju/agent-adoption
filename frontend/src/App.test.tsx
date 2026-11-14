import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "./App";
import type { ApiClient } from "./api/client";
import type { AnalysisResult, Job } from "./api/types";
import demo from "./fixtures/demoResult.json";
import { makeJob } from "./test/factories";

function fakeApi(jobs: Job[]): ApiClient {
  let calls = 0;
  return {
    startAnalysis: vi.fn().mockResolvedValue(makeJob()),
    getJob: vi.fn(() => Promise.resolve(jobs[Math.min(calls++, jobs.length - 1)] as Job)),
    getResult: vi.fn().mockResolvedValue(demo as AnalysisResult),
  };
}

describe("App", () => {
  afterEach(() => window.history.replaceState(null, "", "/"));

  it("?demo=1이면 예시 리포트를 띄운다", () => {
    window.history.replaceState(null, "", "/?demo=1");
    render(<App api={fakeApi([])} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("누리사운드 NS-200");
  });

  it("URL 제출 → 진행 상태 폴링 → 완료되면 리포트", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const api = fakeApi([
        makeJob({ status: "running", step: "collect" }),
        makeJob({ status: "done", step: "done" }),
      ]);
      render(<App api={api} />);
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
      await user.type(screen.getByLabelText("상품 상세페이지 URL"), "https://shop.example.com/products/1");
      await user.click(screen.getByRole("button", { name: "분석 시작" }));

      expect(await screen.findByText("분석 진행 상황")).toBeInTheDocument();
      expect(window.location.search).toBe("?job=abc123def456");
      await act(async () => {
        await vi.advanceTimersByTimeAsync(2500);
      });
      expect(await screen.findByRole("tab", { name: "인지 정확도" })).toBeInTheDocument();
      expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("누리사운드 NS-200");
      expect(api.getResult).toHaveBeenCalledWith("abc123def456");
    } finally {
      vi.useRealTimers();
    }
  });
});
