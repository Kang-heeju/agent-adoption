import { useEffect, useState } from "react";
import type { Job } from "../api/types";
import { formatDateTime, formatElapsed } from "../lib/format";
import { JOB_STATUS_LABEL, PIPELINE_STEPS } from "../lib/labels";
import { Icon } from "./ui/Icon";

type StepState = "done" | "current" | "failed" | "pending";

const STEP_STATE_LABEL: Record<StepState, string> = {
  done: "지남",
  current: "진행 중",
  failed: "여기서 실패",
  pending: "대기",
};
/** 서버가 다시 시작되어 끊긴 분석: 실패와 같은 모양에 말만 다르다. */
const INTERRUPTED_STEP_LABEL = "여기서 중단";
const INTERRUPTED_STATUS_LABEL = "중단됨";

/** 단계별 상태. 건너뛴 단계(예: 검색 키 없음)도 지나간 것으로 표시한다. */
export function stepStates(job: Job | null, interrupted = false): StepState[] {
  if (!job || job.status === "queued") return PIPELINE_STEPS.map(() => "pending");
  if (job.status === "done") return PIPELINE_STEPS.map(() => "done");
  const index = PIPELINE_STEPS.findIndex((step) => step.key === job.step);
  return PIPELINE_STEPS.map((_, i) => {
    if (index < 0) return "pending";
    if (i < index) return "done";
    if (i > index) return "pending";
    return job.status === "failed" || interrupted ? "failed" : "current";
  });
}

interface Props {
  jobId: string;
  job: Job | null;
  pollError: string | null;
  /** 진행 중이던 분석을 서버가 잊었다 (서버 재시작). */
  interrupted?: boolean;
  /** 상태 조회가 실패했지만 계속 다시 확인하는 중이다 (pollError는 마지막 실패 이유). */
  retrying?: boolean;
  resultError: string | null;
  loadingResult: boolean;
  onBack: () => void;
}

function StepList({ states, interrupted }: { states: readonly StepState[]; interrupted: boolean }) {
  return (
    <ol className="steps">
      {PIPELINE_STEPS.map((step, i) => {
        const state = states[i] ?? "pending";
        return (
          <li key={step.key} className={`step step-${state}`} aria-current={state === "current" ? "step" : undefined}>
            <span className="step-dot" aria-hidden="true">
              {state === "done" && <Icon name="check" />}
              {state === "failed" && <Icon name="cross" />}
            </span>
            <span className="step-label">{step.label}</span>
            <span className="step-state">
              {interrupted && state === "failed" ? INTERRUPTED_STEP_LABEL : STEP_STATE_LABEL[state]}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

type AlertProps = Pick<Props, "job" | "pollError" | "retrying" | "resultError">;

function Alerts({ job, pollError, retrying, resultError }: AlertProps) {
  return (
    <>
      {job?.status === "failed" && (
        <p className="alert alert-error" role="alert">
          분석에 실패했습니다: {job.error ?? "원인을 알 수 없습니다."}
        </p>
      )}
      {pollError && retrying && (
        <p className="alert alert-warn" role="status">
          {pollError} 분석은 서버에서 계속 진행되며, 연결되면 이어서 보여 드립니다.
        </p>
      )}
      {pollError && !retrying && (
        <p className="alert alert-error" role="alert">
          {pollError}
        </p>
      )}
      {resultError && (
        <p className="alert alert-error" role="alert">
          결과를 불러오지 못했습니다: {resultError}
        </p>
      )}
    </>
  );
}

interface SummaryProps {
  job: Job | null;
  pollError: string | null;
  interrupted: boolean;
  finished: number;
}

/** 접수한 뒤로 흐른 시간. 분석이 몇 분 걸리므로 멈춘 것이 아님을 보여 준다. */
function Elapsed({ since }: { since: string }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const started = Date.parse(since);
  if (Number.isNaN(started)) return null;
  return <span className="progress-elapsed"> · {formatElapsed(now - started)} 지남</span>;
}

function Summary({ job, pollError, interrupted, finished }: SummaryProps) {
  const total = PIPELINE_STEPS.length;
  const active = job !== null && !interrupted && (job.status === "queued" || job.status === "running");
  return (
    <>
      <div className="progress-summary">
        {interrupted ? (
          <span className="status status-failed">{INTERRUPTED_STATUS_LABEL}</span>
        ) : job ? (
          <span className={`status status-${job.status}`}>{JOB_STATUS_LABEL[job.status]}</span>
        ) : (
          !pollError && <span className="muted">상태를 불러오는 중…</span>
        )}
        <span className="progress-count num">
          {finished}/{total} 단계
          {active && job && <Elapsed since={job.created_at} />}
        </span>
      </div>
      <div
        className="progress-bar"
        role="progressbar"
        aria-label="끝난 단계"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={finished}
      >
        <span style={{ width: `${(finished / total) * 100}%` }} />
      </div>
    </>
  );
}

export function ProgressView({
  jobId,
  job,
  pollError,
  interrupted = false,
  retrying = false,
  resultError,
  loadingResult,
  onBack,
}: Props) {
  const states = stepStates(job, interrupted);
  const failed = job?.status === "failed";
  const stopped = pollError !== null && !retrying;
  const waiting = !failed && !stopped && job?.status !== "done";

  return (
    <section className="progress" aria-busy={!failed && !stopped}>
      <h1>분석 진행 상황</h1>
      {job && <p className="progress-url break">{job.url}</p>}
      <Summary
        job={job}
        pollError={pollError}
        interrupted={interrupted}
        finished={states.filter((state) => state === "done").length}
      />
      {job?.status === "queued" && (
        <p className="muted">앞선 분석이 끝나면 시작합니다. 분석은 한 번에 하나씩 진행됩니다.</p>
      )}
      <StepList states={states} interrupted={interrupted} />
      <Alerts job={job} pollError={pollError} retrying={retrying} resultError={resultError} />
      {loadingResult && <p className="muted">결과를 불러오는 중…</p>}
      {waiting && (
        <p className="muted progress-hint">
          분석은 보통 4–6분 걸립니다(페이지가 길거나 앞선 분석이 있으면 더 걸립니다). 이 주소를 열어 두면 다시
          확인할 수 있습니다(서버를 다시 시작하면 작업 목록은 사라집니다).
        </p>
      )}
      <dl className="meta">
        <dt>작업</dt>
        <dd className="break">{jobId}</dd>
        {job && (
          <>
            <dt>시작</dt>
            <dd>{formatDateTime(job.created_at)}</dd>
          </>
        )}
      </dl>
      <button type="button" className="secondary" onClick={onBack}>
        다른 URL 분석
      </button>
    </section>
  );
}
