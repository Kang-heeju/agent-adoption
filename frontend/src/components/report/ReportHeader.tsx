import type { AnalysisResult } from "../../api/types";
import { formatDateTime } from "../../lib/format";

function isWebUrl(url: string): boolean {
  return /^https?:\/\//i.test(url);
}

/** 어떤 페이지를 언제 분석했는지와, 건너뛰거나 실패한 단계. */
export function ReportHeader({ result, demo }: { result: AnalysisResult; demo: boolean }) {
  const title = result.snapshot.rendered?.title ?? result.url;
  const errors = result.errors ?? [];
  return (
    <header className="report-header">
      {demo && <p className="demo-badge">예시 데이터 (가짜 상품, 실제 쇼핑몰 아님)</p>}
      <h1>{title}</h1>
      <p className="report-url break">
        {isWebUrl(result.url) ? (
          <a href={result.url} target="_blank" rel="noopener noreferrer">
            {result.url}
          </a>
        ) : (
          result.url
        )}
      </p>
      <dl className="report-meta">
        <div>
          <dt>분석</dt>
          <dd>{formatDateTime(result.created_at)}</dd>
        </div>
        <div>
          <dt>수집</dt>
          <dd>{formatDateTime(result.snapshot.collected_at)}</dd>
        </div>
        <div>
          <dt>실행</dt>
          <dd className="break">{result.run_id}</dd>
        </div>
      </dl>
      {errors.length > 0 && (
        <div className="alert alert-warn">
          <strong>건너뛰거나 실패한 단계</strong>
          <ul>
            {errors.map((message, i) => (
              <li key={i}>{message}</li>
            ))}
          </ul>
        </div>
      )}
    </header>
  );
}
