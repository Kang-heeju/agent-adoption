// 백엔드 API(agent_adoption/api/app.py, jobs.py)의 응답 모양.
// 결과 JSON(AnalysisResult)은 스키마에서 생성한 analysisResult.ts를 쓴다.

export type JobStatus = "queued" | "running" | "done" | "failed";

/** 분석 작업. 서버 쪽 결과 경로(result_dir)는 응답에서 빠진다. */
export interface Job {
  id: string;
  url: string;
  status: JobStatus;
  step: string | null;
  created_at: string;
  finished_at: string | null;
  error: string | null;
}

/** 모든 응답의 봉투: {success, data, error} */
export interface Envelope<T> {
  success: boolean;
  data: T | null;
  error: string | null;
}

export type { AnalysisResult } from "./analysisResult";
