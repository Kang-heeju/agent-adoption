import type { RawFetchResult } from "../../../api/analysisResult";

/** 에이전트의 요청이 차단되거나 실패했을 때의 알림. */
export function FetchAlert({ raw }: { raw: RawFetchResult }) {
  if (!raw.blocked && !raw.error) return null;
  return (
    <p className="alert alert-error">
      에이전트 요청이 {raw.blocked ? "차단되었습니다" : "실패했습니다"}: {raw.block_reason ?? raw.error}
    </p>
  );
}
