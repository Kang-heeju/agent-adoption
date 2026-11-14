import { useState } from "react";
import type { AdoptionReport, AdoptionTrial } from "../../../api/analysisResult";
import { isSamePage, shortUrl, TRIAL_STATE_LABEL, trialState, type TrialState } from "../../../lib/adoption";
import { formatInterval, formatPercent } from "../../../lib/format";
import { RateMeter } from "../charts/RateMeter";
import { NotMeasured } from "../parts/Section";

interface Props {
  query: string;
  report: AdoptionReport | null;
  /** 비교 기준이 되는 다른 쪽 측정 (없으면 눈금을 그리지 않는다) */
  reference: AdoptionReport | null;
  referenceLabel: string;
  targetUrl: string;
}

const STATES: readonly TrialState[] = ["adopted", "visited", "skipped"];

function PageName({ url, targetUrl }: { url: string; targetUrl: string }) {
  const ours = isSamePage(url, targetUrl);
  return (
    <span className={ours ? "page page-ours" : "page"}>
      {shortUrl(url)}
      {ours && <span className="tag">이 페이지</span>}
    </span>
  );
}

function TrialPath({ run, targetUrl }: { run: AdoptionTrial; targetUrl: string }) {
  const opened = run.opened ?? [];
  return (
    <dl className="trial-path">
      <dt>노출 위치</dt>
      <dd>검색 결과 {run.target_position}번째</dd>
      <dt>열어 본 페이지</dt>
      <dd>
        {opened.length === 0 ? (
          "없음"
        ) : (
          <ol>
            {opened.map((url, i) => (
              <li key={`${url}-${i}`}>
                <PageName url={url} targetUrl={targetUrl} />
              </li>
            ))}
          </ol>
        )}
      </dd>
      <dt>추천한 페이지</dt>
      <dd>{run.recommended_url ? <PageName url={run.recommended_url} targetUrl={targetUrl} /> : "추천 없음"}</dd>
      <dt>이유</dt>
      <dd>{run.reason ?? "-"}</dd>
    </dl>
  );
}

function Rates({ report, reference, referenceLabel }: Pick<Props, "reference" | "referenceLabel"> & { report: AdoptionReport }) {
  const interval = formatInterval(report.ci_low, report.ci_high);
  return (
    <ul className="meter-list query-rates">
      <li>
        <span className="meter-name">채택률</span>
        <RateMeter
          label="채택률"
          rate={report.adoption_rate}
          low={report.ci_low}
          high={report.ci_high}
          reference={reference?.adoption_rate}
          referenceLabel={referenceLabel}
        />
        <span className="meter-value num">
          {formatPercent(report.adoption_rate)}
          <span className="meter-count">
            {report.selected}/{report.trials}
            {interval && `, 95% 신뢰구간 ${interval}`}
          </span>
        </span>
      </li>
      <li>
        <span className="meter-name">방문률</span>
        <RateMeter label="방문률" rate={report.visit_rate} reference={reference?.visit_rate} referenceLabel={referenceLabel} />
        <span className="meter-value num">
          {formatPercent(report.visit_rate)}
          <span className="meter-count">
            {report.visited}/{report.trials}
          </span>
        </span>
      </li>
    </ul>
  );
}

function Trials({ runs, targetUrl }: { runs: readonly AdoptionTrial[]; targetUrl: string }) {
  const [trial, setTrial] = useState<number | null>(null);
  const selected = runs.find((run) => run.trial === trial) ?? null;
  return (
    <>
      <div className="trial-strip" role="group" aria-label="시행별 결과">
        {runs.map((run, i) => {
          const state = trialState(run);
          return (
            <button
              key={run.trial}
              type="button"
              className={`trial trial-${state}`}
              aria-pressed={run.trial === trial}
              aria-label={`시행 ${i + 1}: ${TRIAL_STATE_LABEL[state]}`}
              onClick={() => setTrial(run.trial === trial ? null : run.trial)}
            >
              {i + 1}
            </button>
          );
        })}
      </div>
      <p className="legend">
        {STATES.map((state) => (
          <span key={state} className="legend-item">
            <span className={`legend-key trial-${state}`} aria-hidden="true" />
            {TRIAL_STATE_LABEL[state]}
          </span>
        ))}
      </p>
      {selected ? (
        <TrialPath run={selected} targetUrl={targetUrl} />
      ) : (
        <p className="muted trial-hint">시행 번호를 누르면 에이전트가 무엇을 열어 보고 무엇을 추천했는지 볼 수 있습니다.</p>
      )}
    </>
  );
}

/** 질의 하나: 채택률·방문률 막대와, 시행을 눌러 보는 에이전트의 경로. */
export function QueryBlock({ query, report, reference, referenceLabel, targetUrl }: Props) {
  const runs = report?.runs ?? [];
  const errors = report?.errors ?? [];
  return (
    <section className="query" aria-label={query}>
      <h3 className="query-title">{query}</h3>
      {!report ? (
        <NotMeasured reason="이 질의는 개선 사본으로 재지 않았습니다" />
      ) : (
        <>
          <Rates report={report} reference={reference} referenceLabel={referenceLabel} />
          {runs.length > 0 && <Trials runs={runs} targetUrl={targetUrl} />}
          {errors.length > 0 && (
            <ul className="errors">
              {errors.map((message, i) => (
                <li key={i}>{message}</li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}
