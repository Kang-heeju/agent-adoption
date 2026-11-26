import { act, renderHook } from "@testing-library/react";
import { ApiError } from "../api/client";
import type { Job } from "../api/types";
import { makeJob } from "../test/factories";
import { FORGOTTEN_JOB, INTERRUPTED_JOB, MAX_CONSECUTIVE_FAILURES, useJobPolling } from "./useJobPolling";

const INTERVAL = 1000;

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("useJobPolling", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("작업이 끝날 때까지 폴링하고 끝나면 멈춘다", async () => {
    const sequence: Job[] = [
      makeJob({ status: "queued" }),
      makeJob({ status: "running", step: "collect" }),
      makeJob({ status: "done", step: "done" }),
    ];
    let calls = 0;
    const getJob = vi.fn(() => Promise.resolve(sequence[Math.min(calls++, sequence.length - 1)] as Job));
    const { result } = renderHook(() => useJobPolling("abc", { getJob, intervalMs: INTERVAL }));

    await advance(0);
    expect(result.current.job?.status).toBe("queued");
    await advance(INTERVAL);
    expect(result.current.job?.step).toBe("collect");
    await advance(INTERVAL);
    expect(result.current.job?.status).toBe("done");
    await advance(INTERVAL * 5);
    expect(getJob).toHaveBeenCalledTimes(3);
  });

  it("작업이 실패해도 멈추고 실패 이유는 job.error에 남는다", async () => {
    const getJob = vi.fn().mockResolvedValue(makeJob({ status: "failed", step: "collect", error: "차단됨" }));
    const { result } = renderHook(() => useJobPolling("abc", { getJob, intervalMs: INTERVAL }));
    await advance(INTERVAL * 3);
    expect(getJob).toHaveBeenCalledTimes(1);
    expect(result.current.job?.error).toBe("차단됨");
    expect(result.current.error).toBeNull();
  });

  it("처음부터 없는 작업(404)이면 바로 멈추고, 서버를 다시 시작하면 기록이 사라진다고 알린다", async () => {
    const getJob = vi.fn().mockRejectedValue(new ApiError(404, "없는 분석입니다."));
    const { result } = renderHook(() => useJobPolling("abc", { getJob, intervalMs: INTERVAL }));
    await advance(INTERVAL * 3);
    expect(getJob).toHaveBeenCalledTimes(1);
    expect(result.current.error).toBe(FORGOTTEN_JOB);
    expect(result.current.interrupted).toBe(false);
  });

  it("보이던 작업이 없는 작업(404)이 되면 서버가 다시 시작되어 중단됐다고 알린다", async () => {
    const getJob = vi
      .fn()
      .mockResolvedValueOnce(makeJob({ status: "running", step: "baseline" }))
      .mockRejectedValue(new ApiError(404, "없는 분석입니다."));
    const { result } = renderHook(() => useJobPolling("abc", { getJob, intervalMs: INTERVAL }));
    await advance(0);
    expect(result.current.interrupted).toBe(false);
    await advance(INTERVAL * 4);
    expect(getJob).toHaveBeenCalledTimes(2);
    expect(result.current.error).toBe(INTERRUPTED_JOB);
    expect(INTERRUPTED_JOB).toBe("서버가 다시 시작되어 이 분석이 중단됐습니다. 다시 시도해 주세요.");
    expect(result.current.interrupted).toBe(true);
    expect(result.current.job?.step).toBe("baseline"); // 어디까지 갔는지는 남긴다
  });

  it("일시적 오류는 다시 시도하고, 연속으로 실패하면 멈춘다", async () => {
    const getJob = vi.fn().mockRejectedValue(new ApiError(0, "서버에 연결하지 못했습니다."));
    const { result } = renderHook(() => useJobPolling("abc", { getJob, intervalMs: INTERVAL }));
    await advance(INTERVAL * 10);
    expect(getJob).toHaveBeenCalledTimes(MAX_CONSECUTIVE_FAILURES);
    expect(result.current.error).toBe("서버에 연결하지 못했습니다.");
  });

  it("오류 뒤에 성공하면 오류를 지운다", async () => {
    const getJob = vi
      .fn()
      .mockRejectedValueOnce(new ApiError(502, "잠깐 오류"))
      .mockResolvedValue(makeJob({ status: "running", step: "truth" }));
    const { result } = renderHook(() => useJobPolling("abc", { getJob, intervalMs: INTERVAL }));
    await advance(0);
    expect(result.current.error).toBe("잠깐 오류");
    await advance(INTERVAL);
    expect(result.current.error).toBeNull();
    expect(result.current.job?.step).toBe("truth");
  });

  it("언마운트하면 폴링을 멈춘다", async () => {
    const getJob = vi.fn().mockResolvedValue(makeJob({ status: "running", step: "collect" }));
    const { unmount } = renderHook(() => useJobPolling("abc", { getJob, intervalMs: INTERVAL }));
    await advance(0);
    unmount();
    await advance(INTERVAL * 5);
    expect(getJob).toHaveBeenCalledTimes(1);
  });

  it("접근 코드가 없거나 틀리면(401) 바로 멈춘다", async () => {
    const getJob = vi.fn().mockRejectedValue(new ApiError(401, "접근 코드가 필요합니다."));
    const { result } = renderHook(() => useJobPolling("abc", { getJob, intervalMs: INTERVAL }));

    await advance(0);
    expect(result.current.error).toBe("접근 코드가 필요합니다.");
    await advance(INTERVAL * 5);
    expect(getJob).toHaveBeenCalledTimes(1);
  });
});
