import { readAccessCode } from "./accessCode";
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

const RETRY_LATER = "잠시 후 다시 시도해 주세요.";
const UNREACHABLE = `서버에 연결하지 못했습니다. ${RETRY_LATER}`;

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
    // 서버가 내려가 있으면 앞단 프록시가 본문 없는 502를 준다.
    throw new ApiError(response.status, `서버가 응답하지 못했습니다 (HTTP ${response.status}). ${RETRY_LATER}`);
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

/** 접근 코드가 있으면 Authorization 헤더를 붙인다. */
function withCode(init: RequestInit | undefined, code: string | null): RequestInit | undefined {
  if (!code) return init;
  return { ...init, headers: { ...(init?.headers as Record<string, string> | undefined), Authorization: `Bearer ${code}` } };
}

export function createApiClient(
  fetchFn: FetchFn = (...args) => fetch(...args),
  getCode: () => string | null = readAccessCode,
): ApiClient {
  const call = <T>(path: string, init?: RequestInit) => request<T>(fetchFn, path, withCode(init, getCode()));
  return {
    startAnalysis: (url) =>
      call<Job>("/api/analyses", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      }),
    getJob: (id) => call<Job>(`/api/analyses/${encodeURIComponent(id)}`),
    getResult: async (id) =>
      assertResult(await call<AnalysisResult>(`/api/analyses/${encodeURIComponent(id)}/result`)),
  };
}

/** 서버가 접근 코드를 요구하면(401) onUnauthorized를 부른다. 오류는 그대로 던진다. */
export function watchUnauthorized(api: ApiClient, onUnauthorized: () => void): ApiClient {
  const watch =
    <A extends unknown[], R>(send: (...args: A) => Promise<R>) =>
    async (...args: A): Promise<R> => {
      try {
        return await send(...args);
      } catch (exc) {
        if (exc instanceof ApiError && exc.status === 401) onUnauthorized();
        throw exc;
      }
    };
  return {
    startAnalysis: watch(api.startAnalysis),
    getJob: watch(api.getJob),
    getResult: watch(api.getResult),
  };
}

export const apiClient = createApiClient();
