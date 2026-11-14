import { apiClient, type ApiClient } from "./api/client";
import type { AnalysisResult } from "./api/types";
import demoResult from "./fixtures/demoResult.json";
import { useRoute } from "./hooks/useRoute";
import { JobPage } from "./pages/JobPage";
import { SubmitPage } from "./pages/SubmitPage";
import { ReportView } from "./components/report/ReportView";

const DEMO_RESULT = demoResult as AnalysisResult;

export function App({ api = apiClient }: { api?: ApiClient }) {
  const [route, navigate] = useRoute();
  const goHome = () => navigate({ name: "home" });

  return (
    <div className="app">
      <header className="app-header">
        <a
          className="brand"
          href="./"
          onClick={(event) => {
            event.preventDefault();
            goHome();
          }}
        >
          <svg className="brand-mark" viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" focusable="false">
            <path d="M2 4h16M2 8.5h10M2 13h7M2 17.5h5" />
          </svg>
          에이전트 채택률 분석
        </a>
        <span className="brand-sub">AI 에이전트가 상품 페이지를 읽고 추천하는지 측정합니다</span>
      </header>
      <main className="app-main">
        {route.name === "home" && (
          <SubmitPage
            startAnalysis={api.startAnalysis}
            onStarted={(job) => navigate({ name: "job", jobId: job.id })}
            onDemo={() => navigate({ name: "demo" })}
            example={DEMO_RESULT.static_check?.metrics}
          />
        )}
        {route.name === "job" && <JobPage key={route.jobId} jobId={route.jobId} api={api} onBack={goHome} />}
        {route.name === "demo" && <ReportView result={DEMO_RESULT} demo />}
      </main>
    </div>
  );
}
