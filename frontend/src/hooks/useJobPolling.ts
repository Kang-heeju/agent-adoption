import { useEffect, useState } from "react";
import { ApiError } from "../api/client";
import type { Job, JobStatus } from "../api/types";

export const POLL_INTERVAL_MS = 2000;
/** 연속으로 이만큼 실패하면 폴링을 멈춘다. */
export const MAX_CONSECUTIVE_FAILURES = 3;

export function isFinished(status: JobStatus): boolean {
  return status === "done" || status === "failed";
}

export interface PollingState {
  job: Job | null;
  /** 폴링을 멈추게 한 오류 (작업 실패는 job.error에 있다). */
  error: string | null;
}

interface Options {
  getJob: (id: string) => Promise<Job>;
  intervalMs?: number;
}

/** 작업이 끝날 때(done/failed)까지 상태를 주기적으로 가져온다. */
export function useJobPolling(jobId: string, { getJob, intervalMs = POLL_INTERVAL_MS }: Options) {
  const [state, setState] = useState<PollingState>({ job: null, error: null });

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let failures = 0;
    setState({ job: null, error: null });

    const poll = async () => {
      try {
        const job = await getJob(jobId);
        if (cancelled) return;
        failures = 0;
        setState({ job, error: null });
        if (!isFinished(job.status)) timer = setTimeout(poll, intervalMs);
      } catch (exc) {
        if (cancelled) return;
        failures += 1;
        const message = exc instanceof Error ? exc.message : String(exc);
        // 없는 작업(404)과 접근 코드 문제(401)는 다시 물어도 같다.
        const hopeless = exc instanceof ApiError && (exc.status === 404 || exc.status === 401);
        const fatal = hopeless || failures >= MAX_CONSECUTIVE_FAILURES;
        setState((prev) => ({ job: prev.job, error: message }));
        if (!fatal) timer = setTimeout(poll, intervalMs);
      }
    };

    void poll();
    return () => {
      cancelled = true;
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [jobId, getJob, intervalMs]);

  return state;
}
