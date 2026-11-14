// 테스트용 값 만들기.
import type { AnalysisResult, Job } from "../api/types";

export function makeJob(changes: Partial<Job> = {}): Job {
  return {
    id: "abc123def456",
    url: "https://shop.example.com/products/1",
    status: "queued",
    step: null,
    created_at: "2026-11-10T06:00:00Z",
    finished_at: null,
    error: null,
    ...changes,
  };
}

/** 정적 검사·측정이 하나도 없는 최소 결과 (스키마 필수 필드만). */
export function minimalResult(): AnalysisResult {
  return {
    run_id: "run-min",
    url: "https://shop.example.com/products/1",
    created_at: "2026-11-10T06:00:00Z",
    snapshot: {
      snapshot_id: "snap-min",
      url: "https://shop.example.com/products/1",
      collected_at: "2026-11-10T05:59:00Z",
      raw: {
        requested_url: "https://shop.example.com/products/1",
        profile: "claude-user",
        user_agent: "test-agent",
        status_code: 403,
        blocked: true,
        block_reason: "HTTP 403",
      },
    },
    errors: ["모델이 없어 정답 추출과 에이전트 측정을 건너뛰었습니다."],
  };
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}
