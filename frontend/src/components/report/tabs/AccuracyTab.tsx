import { useState } from "react";
import type { AccuracyReport } from "../../../api/analysisResult";
import { accuracyByCause, distinctAnswers, type FactView, type TrialScore } from "../../../lib/facts";
import { formatDelta, formatPercent } from "../../../lib/format";
import { CAUSE_LABEL } from "../../../lib/labels";
import { PercentAxis } from "../charts/Dumbbell";
import { RateMeter } from "../charts/RateMeter";
import { CauseTag } from "../parts/Badges";
import { CauseFilter } from "../parts/CauseFilter";
import { NotMeasured, Section } from "../parts/Section";
import { TrialPips } from "../parts/TrialPips";
import { otherVariant, VARIANT_LABEL, VariantToggle } from "../parts/VariantToggle";
import type { ReportUi } from "../reportUi";
import type { TabProps } from "./types";

const DESCRIPTION =
  "에이전트가 web fetch로 받은 글자만 보고 정답 항목(가격·배송·옵션·스펙)을 맞히는지 잽니다. 항목마다 여러 번 물어 채점합니다.";

function hasMiss(score: TrialScore | null): boolean {
  return score !== null && score.correct < score.total;
}

function Headline({ report, other, ui }: { report: AccuracyReport; other: AccuracyReport | null | undefined; ui: ReportUi }) {
  const items = report.items ?? [];
  const correct = items.filter((item) => item.correct).length;
  // 변화량은 어느 쪽을 보고 있든 원본 → 개선 후 방향으로 적는다.
  const [before, after] = ui.variant === "after" ? [other, report] : [report, other];
  const delta = other ? formatDelta(before?.accuracy, after?.accuracy) : null;
  return (
    <div className="headline-stat">
      <p className="headline-label">{ui.compared ? `${VARIANT_LABEL[ui.variant]} 인지 정확도` : "인지 정확도"}</p>
      <p className="headline-value">{formatPercent(report.accuracy)}</p>
      <p className="headline-note">
        답 {items.length}개 중 {correct}개 맞힘
        {other && (
          <span className="block">
            {VARIANT_LABEL[otherVariant(ui.variant)]} {formatPercent(other.accuracy)}
            {delta && ` (${delta})`}
          </span>
        )}
      </p>
      <p className="headline-meta">
        모델 {report.model},{" "}
        {report.trials > 0 ? `항목마다 ${report.trials}회 질문` : "페이지를 받지 못해 질문하지 않음 (모두 틀림으로 처리)"}
      </p>
    </div>
  );
}

function ByCause({ views, ui }: { views: readonly FactView[]; ui: ReportUi }) {
  const rows = accuracyByCause(views, ui.variant);
  const reference = new Map(
    ui.compared ? accuracyByCause(views, otherVariant(ui.variant)).map((row) => [row.cause, row.rate]) : [],
  );
  return (
    <div className="by-cause">
      <h3>원인별 정답률</h3>
      <p className="sect-desc">전달되는 항목은 맞히고, 도중에 사라진 항목은 틀립니다. 원인을 누르면 아래 표를 거릅니다.</p>
      <div className="meter-axis">
        <PercentAxis />
      </div>
      <ul className="meter-list">
        {rows.map((row) => (
          <li key={row.cause}>
            <button
              type="button"
              className="meter-name"
              aria-pressed={ui.cause === row.cause}
              onClick={() => ui.setCause(ui.cause === row.cause ? null : row.cause)}
            >
              {CAUSE_LABEL[row.cause]}
            </button>
            <RateMeter
              label={`${CAUSE_LABEL[row.cause]} 정답률`}
              rate={row.rate}
              reference={reference.get(row.cause)}
              referenceLabel={VARIANT_LABEL[otherVariant(ui.variant)]}
            />
            <span className="meter-value num">
              {formatPercent(row.rate)}
              <span className="meter-count">
                {row.correct}/{row.total}
              </span>
            </span>
          </li>
        ))}
      </ul>
      {ui.compared && (
        <p className="legend">
          <span className="legend-key legend-fill" aria-hidden="true" />
          {VARIANT_LABEL[ui.variant]}
          <span className="legend-key legend-ref" aria-hidden="true" />
          {VARIANT_LABEL[otherVariant(ui.variant)]}
        </p>
      )}
    </div>
  );
}

function Answers({ score }: { score: TrialScore | null }) {
  const answers = distinctAnswers(score);
  if (!score) return <span className="not-measured">측정 안 됨</span>;
  return (
    <ul className="answers">
      {answers.map((answer) => (
        <li key={answer ?? ""}>{answer ?? <span className="muted">답 못 함</span>}</li>
      ))}
    </ul>
  );
}

function FactTable({ rows, ui }: { rows: readonly FactView[]; ui: ReportUi }) {
  const other = otherVariant(ui.variant);
  return (
    <div className="table-scroll">
      <table className="fact-table">
        <thead>
          <tr>
            <th scope="col">정답 항목</th>
            <th scope="col">정답</th>
            <th scope="col">에이전트 답</th>
            <th scope="col">채점</th>
            {ui.compared && <th scope="col">{VARIANT_LABEL[other]}</th>}
            <th scope="col">원인</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((view) => {
            const selected = view.key === ui.selectedKey;
            return (
              <tr key={view.key} className="lane-row" data-selected={selected} onClick={() => ui.selectFact(view.key)}>
                <th scope="row">
                  <button type="button" className="row-button" aria-expanded={selected}>
                    {view.label}
                  </button>
                  {view.fromImage && <span className="tag">이미지</span>}
                </th>
                <td>{view.expected ?? "-"}</td>
                <td>
                  <Answers score={view[ui.variant]} />
                </td>
                <td>
                  <TrialPips score={view[ui.variant]} />
                </td>
                {ui.compared && (
                  <td>
                    <TrialPips score={view[other]} />
                  </td>
                )}
                <td>
                  <CauseTag cause={view.cause} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function FactsSection({ measured, ui }: { measured: readonly FactView[]; ui: ReportUi }) {
  const [missOnly, setMissOnly] = useState(false);
  const rows = measured.filter(
    (view) => (ui.cause === null || view.cause === ui.cause) && (!missOnly || hasMiss(view[ui.variant])),
  );
  return (
    <Section id="accuracy-facts" title="항목별 답" description="항목을 누르면 질문, 시행별 답, 원인과 처방이 열립니다.">
      {measured.length === 0 ? (
        <NotMeasured reason="채점한 항목이 없습니다" />
      ) : (
        <>
          <div className="filter-row">
            <CauseFilter views={measured} cause={ui.cause} onChange={ui.setCause} />
            <label className="check">
              <input type="checkbox" checked={missOnly} onChange={(event) => setMissOnly(event.target.checked)} />
              틀린 답이 있는 항목만
            </label>
          </div>
          {rows.length === 0 ? <p className="muted">조건에 맞는 항목이 없습니다.</p> : <FactTable rows={rows} ui={ui} />}
        </>
      )}
    </Section>
  );
}

/** 인지 정확도: 정답률, 원인별 정답률, 항목별 답과 채점. */
export function AccuracyTab({ result, views, ui }: TabProps) {
  const baseline = result.baseline?.accuracy;
  const improved = result.comparison?.after.accuracy;
  const report = ui.variant === "after" ? improved : baseline;
  const other = ui.compared ? (ui.variant === "after" ? baseline : improved) : null;

  if (!baseline) {
    return (
      <Section id="accuracy" title="인지 정확도" description={DESCRIPTION}>
        <NotMeasured reason={result.ground_truth ? undefined : "정답이 없어 측정하지 않았습니다"} />
      </Section>
    );
  }

  const measured = views.filter((view) => view.before !== null || view.after !== null);
  const errors = report?.errors ?? [];

  return (
    <>
      <Section id="accuracy" title="인지 정확도" description={DESCRIPTION} controls={<VariantToggle ui={ui} />}>
        {!report ? (
          <NotMeasured reason="개선 사본의 인지 정확도를 재지 않았습니다" />
        ) : (
          <div className="stat-split">
            <Headline report={report} other={other} ui={ui} />
            <ByCause views={measured} ui={ui} />
          </div>
        )}
        {errors.length > 0 && (
          <ul className="errors">
            {errors.map((message, i) => (
              <li key={i}>{message}</li>
            ))}
          </ul>
        )}
      </Section>
      <FactsSection measured={measured} ui={ui} />
    </>
  );
}
