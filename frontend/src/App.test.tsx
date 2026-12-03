import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "./App";
import { ApiError, type ApiClient } from "./api/client";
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
  afterEach(() => {
    window.history.replaceState(null, "", "/");
    window.localStorage.clear();
  });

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

  it("서버가 접근 코드를 요구하면 입력란을 띄우고, 저장하면 하던 요청을 이어서 보낸다", async () => {
    const api = fakeApi([makeJob({ status: "running", step: "collect" })]);
    api.startAnalysis = vi
      .fn()
      .mockRejectedValueOnce(new ApiError(401, "접근 코드가 필요합니다."))
      .mockResolvedValue(makeJob());
    render(<App api={api} />);
    const user = userEvent.setup();
    expect(screen.queryByLabelText("접근 코드")).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("상품 상세페이지 URL"), "https://shop.example.com/products/1");
    await user.click(screen.getByRole("button", { name: "분석 시작" }));

    const code = await screen.findByLabelText("접근 코드");
    await user.type(code, "열려라");
    await user.click(screen.getByRole("button", { name: "코드 저장" }));
    expect(screen.getByText(/영문/)).toBeInTheDocument();
    await user.clear(code);
    await user.type(code, "open-sesame");
    await user.click(screen.getByRole("button", { name: "코드 저장" }));

    expect(window.localStorage.getItem("agent-adoption.access-code")).toBe("open-sesame");
    // "분석 시작"을 다시 누르지 않아도 넣어 둔 주소로 분석이 시작된다.
    expect(await screen.findByText("분석 진행 상황")).toBeInTheDocument();
    expect(api.startAnalysis).toHaveBeenCalledTimes(2);
    expect(api.startAnalysis).toHaveBeenLastCalledWith("https://shop.example.com/products/1");
    expect(screen.queryByLabelText("접근 코드")).not.toBeInTheDocument();
  });

  it("저장한 접근 코드가 틀리면 입력란이 다시 뜨고 틀렸다고 알린다", async () => {
    const api = fakeApi([makeJob({ status: "running", step: "collect" })]);
    api.startAnalysis = vi
      .fn()
      .mockRejectedValueOnce(new ApiError(401, "접근 코드가 필요합니다."))
      .mockRejectedValue(new ApiError(401, "접근 코드가 맞지 않습니다."));
    render(<App api={api} />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("상품 상세페이지 URL"), "https://shop.example.com/products/1");
    await user.click(screen.getByRole("button", { name: "분석 시작" }));
    await user.type(await screen.findByLabelText("접근 코드"), "wrong-code");
    await user.click(screen.getByRole("button", { name: "코드 저장" }));

    expect(await screen.findByText("접근 코드가 맞지 않습니다.")).toBeInTheDocument();
    expect(screen.getByLabelText("접근 코드")).toBeInTheDocument();
    expect(api.startAnalysis).toHaveBeenCalledTimes(2); // 틀린 코드로 계속 다시 보내지 않는다
  });
});
