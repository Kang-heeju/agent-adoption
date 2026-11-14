import { pooledVisit, queryViews, reportOf } from "../../../lib/adoption";
import { formatDelta, formatPercent } from "../../../lib/format";
import { pooledAdoption } from "../../../lib/summary";
import { NotMeasured, Section } from "../parts/Section";
import { otherVariant, VARIANT_LABEL, VariantToggle } from "../parts/VariantToggle";
import { QueryBlock } from "./QueryBlock";
import type { TabProps } from "./types";

const DESCRIPTION =
  "실제 검색 결과에 이 페이지를 끼워 넣고, 에이전트가 결과를 스스로 열어 본 뒤 이 상품을 추천한 비율입니다. 방문률은 이 페이지를 열어 본 비율.";

interface StatProps {
  label: string;
  rate: number | null;
  count: string;
  otherLabel: string | null;
  otherRate: number | null;
  /** 지금 보는 값이 개선 후인지 (변화량은 항상 원본 → 개선 후 방향으로 적는다) */
  isAfter: boolean;
}

function Stat({ label, rate, count, otherLabel, otherRate, isAfter }: StatProps) {
  const delta = otherLabel ? (isAfter ? formatDelta(otherRate, rate) : formatDelta(rate, otherRate)) : null;
  return (
    <div className="headline-stat">
      <p className="headline-label">{label}</p>
      <p className="headline-value">{formatPercent(rate)}</p>
      <p className="headline-note">
        {count}
        {otherLabel && (
          <span className="block">
            {otherLabel} {formatPercent(otherRate)}
            {delta && ` (${delta})`}
          </span>
        )}
      </p>
    </div>
  );
}

/** 채택률: 전체 채택률·방문률과 질의별 시행. */
export function AdoptionTab({ result, ui }: TabProps) {
  const queries = queryViews(result);
  if (queries.length === 0) {
    return (
      <Section id="adoption" title="채택률" description={DESCRIPTION}>
        <NotMeasured reason={result.baseline ? "검색 결과가 없어 채택률을 재지 않았습니다" : undefined} />
      </Section>
    );
  }

  const other = otherVariant(ui.variant);
  const sets = { before: result.baseline?.adoption, after: result.comparison?.after.adoption };
  const adoption = pooledAdoption(sets[ui.variant]);
  const visit = pooledVisit(sets[ui.variant]);
  const otherLabel = ui.compared ? VARIANT_LABEL[other] : null;
  const prefix = ui.compared ? `${VARIANT_LABEL[ui.variant]} ` : "";
  const marks = ui.compared
    ? `막대 아래 가로선은 95% 신뢰구간, 세로 눈금은 ${VARIANT_LABEL[other]} 값입니다.`
    : "막대 아래 가로선은 95% 신뢰구간입니다.";

  return (
    <>
      <Section id="adoption" title="채택률" description={DESCRIPTION} controls={<VariantToggle ui={ui} />}>
        <div className="stat-pair">
          <Stat
            label={`${prefix}채택률`}
            rate={adoption.rate}
            count={`${adoption.trials}회 중 ${adoption.selected}회 추천`}
            otherLabel={otherLabel}
            otherRate={pooledAdoption(sets[other]).rate}
            isAfter={ui.variant === "after"}
          />
          <Stat
            label={`${prefix}방문률`}
            rate={visit.rate}
            count={`${visit.trials}회 중 ${visit.visited}회 열어 봄`}
            otherLabel={otherLabel}
            otherRate={pooledVisit(sets[other]).rate}
            isAfter={ui.variant === "after"}
          />
        </div>
        <p className="headline-meta">
          모델 {queries[0]?.before.model}, 질의 {queries.length}개
        </p>
      </Section>

      <Section id="adoption-queries" title="질의별 결과" description={marks}>
        {queries.map((view) => (
          <QueryBlock
            key={view.query}
            query={view.query}
            report={reportOf(view, ui.variant)}
            reference={ui.compared ? reportOf(view, other) : null}
            referenceLabel={VARIANT_LABEL[other]}
            targetUrl={result.url}
          />
        ))}
      </Section>
    </>
  );
}
