import type { ApiClient } from "../api/client";
import { ProgressView } from "../components/ProgressView";
import { ReportView } from "../components/report/ReportView";
import { useAnalysisResult } from "../hooks/useAnalysisResult";
import { useJobPolling } from "../hooks/useJobPolling";

interface Props {
  jobId: string;
  api: ApiClient;
  onBack: () => void;
}

/** 작업이 끝날 때까지 진행 상태를, 끝나면 리포트를 보여준다. */
export function JobPage({ jobId, api, onBack }: Props) {
  const { job, error, interrupted, retrying } = useJobPolling(jobId, { getJob: api.getJob });
  const done = job?.status === "done";
  const loaded = useAnalysisResult(jobId, done, api.getResult);

  if (done && loaded.result) return <ReportView result={loaded.result} />;
  return (
    <ProgressView
      jobId={jobId}
      job={job}
      pollError={error}
      interrupted={interrupted}
      retrying={retrying}
      resultError={loaded.error}
      loadingResult={done && !loaded.error}
      onBack={onBack}
    />
  );
}
