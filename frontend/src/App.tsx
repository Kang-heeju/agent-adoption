import { useMemo, useState } from "react";
import { saveAccessCode } from "./api/accessCode";
import { apiClient, watchUnauthorized, type ApiClient } from "./api/client";
import type { AnalysisResult } from "./api/types";
import demoResult from "./fixtures/demoResult.json";
import { AccessGate } from "./components/AccessGate";
import { useRoute } from "./hooks/useRoute";
import { factViews } from "./lib/facts";
import { JobPage } from "./pages/JobPage";
import { SubmitPage } from "./pages/SubmitPage";
import { ReportView } from "./components/report/ReportView";

const DEMO_RESULT = demoResult as AnalysisResult;
const DEMO_FACTS = factViews(DEMO_RESULT);

export function App({ api = apiClient }: { api?: ApiClient }) {
  const [route, navigate] = useRoute();
  const goHome = () => navigate({ name: "home" });
  // 서버가 접근 코드를 요구하면(401) 입력란을 띄운다. 저장하면 진행 화면은 다시 조회한다.
  const [access, setAccess] = useState({ locked: false, unlocks: 0 });
  const guarded = useMemo(
    () => watchUnauthorized(api, () => setAccess((prev) => ({ ...prev, locked: true }))),
    [api],
  );
  const unlock = (code: string) => {
    saveAccessCode(code);
    setAccess((prev) => ({ locked: false, unlocks: prev.unlocks + 1 }));
  };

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
        {route.name !== "home" && (
          <a
            className="header-action"
            href="./"
            onClick={(event) => {
              event.preventDefault();
              goHome();
            }}
          >
            다른 URL 분석
          </a>
        )}
      </header>
      <main className="app-main">
        {access.locked && route.name !== "demo" && <AccessGate onSave={unlock} />}
        {route.name === "home" && (
          <SubmitPage
            startAnalysis={guarded.startAnalysis}
            onStarted={(job) => navigate({ name: "job", jobId: job.id })}
            onDemo={() => navigate({ name: "demo" })}
            unlocks={access.unlocks}
            example={DEMO_RESULT.static_check?.metrics}
            exampleFacts={DEMO_FACTS}
          />
        )}
        {route.name === "job" && <JobPage key={`${route.jobId}:${access.unlocks}`} jobId={route.jobId} api={guarded} onBack={goHome} />}
        {route.name === "demo" && <ReportView result={DEMO_RESULT} demo />}
      </main>
    </div>
  );
}
