import type { AnalysisResult } from "../../api/types";
import { formatDateTime } from "../../lib/format";

function isWebUrl(url: string): boolean {
  return /^https?:\/\//i.test(url);
}

function hostOf(url: string): string {
  try {
    return new URL(url).host || url;
  } catch {
    return url;
  }
}

/** 상품명(렌더링한 페이지의 제목). 브라우저도 오류 페이지를 받았으면 그 제목("Access Denied")은 상품명이 아니다. */
function reportTitle(result: AnalysisResult): string {
  const rendered = result.snapshot.rendered;
  if (rendered?.status_code != null && rendered.status_code >= 400) return hostOf(result.url);
  return rendered?.title?.trim() || hostOf(result.url);
}

/** 여러 줄로 온 안내(첫 줄은 무슨 일인지, 나머지는 항목별 사유)는 목록으로 나눠 보여준다. */
function ErrorMessage({ message }: { message: string }) {
  const [head, ...rest] = message.split("\n").filter((line) => line.trim() !== "");
  if (rest.length === 0) return <>{message}</>;
  return (
    <>
      {head}
      <ul>
        {rest.map((line, i) => (
          <li key={i}>{line}</li>
        ))}
      </ul>
    </>
  );
}

/** 어떤 페이지를 언제 분석했는지와, 건너뛰거나 실패한 단계. */
export function ReportHeader({ result, demo }: { result: AnalysisResult; demo: boolean }) {
  const title = reportTitle(result);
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
              <li key={i}>
                <ErrorMessage message={message} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </header>
  );
}
