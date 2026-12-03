import { useEffect, useState } from "react";
import { ApiError } from "../api/client";
import type { Job, JobStatus } from "../api/types";

export const POLL_INTERVAL_MS = 2000;
/** 조회가 실패하면 간격을 두 배씩 늘리되 이보다 길게 기다리지는 않는다. */
export const MAX_RETRY_INTERVAL_MS = 15000;

/** 보이던 작업이 사라졌다: 서버는 작업 목록을 메모리에만 두므로 다시 시작하면 진행 중이던 분석이 끊긴다. */
export const INTERRUPTED_JOB = "서버가 다시 시작되어 이 분석이 중단됐습니다. 다시 시도해 주세요.";
/** 처음부터 없는 작업: 옛 주소를 열었거나 작업 번호가 틀렸다. */
export const FORGOTTEN_JOB =
  "없는 분석입니다. 서버를 다시 시작하면 이전 분석 기록은 사라집니다. 주소를 다시 분석해 주세요.";

export function isFinished(status: JobStatus): boolean {
  return status === "done" || status === "failed";
}

export interface PollingState {
  job: Job | null;
  /** 폴링을 멈추게 한 오류 (작업 실패는 job.error에 있다). */
  error: string | null;
  /** 진행 중이던 작업을 서버가 잊었다 (서버 재시작). job에는 마지막으로 본 상태가 남는다. */
  interrupted: boolean;
  /** 조회가 실패했지만 계속 다시 확인하는 중이다 (연결 끊김, 서버 일시 오류). */
  retrying: boolean;
}

const INITIAL: PollingState = { job: null, error: null, interrupted: false, retrying: false };

interface Options {
  getJob: (id: string) => Promise<Job>;
  intervalMs?: number;
}

/** 작업이 끝날 때(done/failed)까지 상태를 주기적으로 가져온다. */
export function useJobPolling(jobId: string, { getJob, intervalMs = POLL_INTERVAL_MS }: Options) {
  const [state, setState] = useState<PollingState>(INITIAL);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let failures = 0;
    let seen = false;
    setState(INITIAL);

    const poll = async () => {
      try {
        const job = await getJob(jobId);
        if (cancelled) return;
        failures = 0;
        seen = true;
        setState({ job, error: null, interrupted: false, retrying: false });
        if (!isFinished(job.status)) timer = setTimeout(poll, intervalMs);
      } catch (exc) {
        if (cancelled) return;
        failures += 1;
        const missing = exc instanceof ApiError && exc.status === 404;
        const interrupted = missing && seen;
        const message = missing
          ? interrupted
            ? INTERRUPTED_JOB
            : FORGOTTEN_JOB
          : exc instanceof Error
            ? exc.message
            : String(exc);
        // 없는 작업(404)과 접근 코드 문제(401)는 다시 물어도 같다. 그 밖의 오류(연결 끊김, 서버 일시
        // 오류)에서는 분석이 서버에서 계속 돌고 있을 수 있으므로 멈추지 않고 간격만 늘린다.
        const hopeless = missing || (exc instanceof ApiError && exc.status === 401);
        setState((prev) => ({ job: prev.job, error: message, interrupted, retrying: !hopeless }));
        if (!hopeless) {
          timer = setTimeout(poll, Math.min(intervalMs * 2 ** (failures - 1), MAX_RETRY_INTERVAL_MS));
        }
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
