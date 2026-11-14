import type { AnalysisResult, Envelope, Job } from "./types";

/** API 호출 실패. status 0은 서버에 닿지 못한 경우. */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export interface ApiClient {
  startAnalysis(url: string): Promise<Job>;
  getJob(id: string): Promise<Job>;
  getResult(id: string): Promise<AnalysisResult>;
}

type FetchFn = typeof fetch;

const UNREACHABLE = "서버에 연결하지 못했습니다. 백엔드(agent-adoption serve)가 실행 중인지 확인하세요.";

function isEnvelope(body: unknown): body is Envelope<unknown> {
  return typeof body === "object" && body !== null && "success" in body;
}

async function request<T>(fetchFn: FetchFn, path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetchFn(path, init);
  } catch {
    throw new ApiError(0, UNREACHABLE);
  }
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    throw new ApiError(response.status, `서버 응답을 읽지 못했습니다 (HTTP ${response.status}). ${UNREACHABLE}`);
  }
  if (!isEnvelope(body)) {
    throw new ApiError(response.status, `예상하지 못한 응답 형식입니다 (HTTP ${response.status}).`);
  }
  if (!response.ok || !body.success || body.data === null) {
    throw new ApiError(response.status, body.error ?? `요청에 실패했습니다 (HTTP ${response.status}).`);
  }
  return body.data as T;
}

function assertResult(data: AnalysisResult): AnalysisResult {
  if (typeof data.run_id !== "string" || typeof data.snapshot !== "object" || data.snapshot === null) {
    throw new ApiError(200, "분석 결과의 형식이 올바르지 않습니다.");
  }
  return data;
}

export function createApiClient(fetchFn: FetchFn = (...args) => fetch(...args)): ApiClient {
  return {
    startAnalysis: (url) =>
      request<Job>(fetchFn, "/api/analyses", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      }),
    getJob: (id) => request<Job>(fetchFn, `/api/analyses/${encodeURIComponent(id)}`),
    getResult: async (id) =>
      assertResult(
        await request<AnalysisResult>(fetchFn, `/api/analyses/${encodeURIComponent(id)}/result`),
      ),
  };
}

export const apiClient = createApiClient();
