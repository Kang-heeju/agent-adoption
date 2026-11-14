import { useEffect, useState } from "react";
import type { AnalysisResult } from "../api/types";

export interface ResultState {
  result: AnalysisResult | null;
  error: string | null;
}

/** enabled가 true가 되면 결과 JSON을 한 번 가져온다. */
export function useAnalysisResult(
  jobId: string,
  enabled: boolean,
  getResult: (id: string) => Promise<AnalysisResult>,
): ResultState {
  const [state, setState] = useState<ResultState>({ result: null, error: null });

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    getResult(jobId).then(
      (result) => !cancelled && setState({ result, error: null }),
      (exc: unknown) =>
        !cancelled &&
        setState({ result: null, error: exc instanceof Error ? exc.message : String(exc) }),
    );
    return () => {
      cancelled = true;
    };
  }, [jobId, enabled, getResult]);

  return state;
}
