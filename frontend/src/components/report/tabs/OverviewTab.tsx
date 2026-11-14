import { groupByCause, type FactView } from "../../../lib/facts";
import { formatPText } from "../../../lib/format";
import { funnelStages } from "../../../lib/pipeline";
import { pooledAdoption } from "../../../lib/summary";
import { overviewNumbers } from "../../../lib/overviewNumbers";
import { Icon } from "../../ui/Icon";
import { Dumbbell } from "../charts/Dumbbell";
import { FunnelMini } from "../charts/Funnel";
import { CauseTag, PassMark, SeverityBadge } from "../parts/Badges";
import { BeforeAfter } from "../parts/BeforeAfter";
import { sortFindings } from "../parts/Findings";
import { NotMeasured, Section } from "../parts/Section";
import type { ReportUi, TabId } from "../reportUi";
import type { TabProps } from "./types";

const TOP_FINDINGS = 3;

function Jump({ ui, tab, children }: { ui: ReportUi; tab: TabId; children: string }) {
  return (
    <button type="button" className="text-button jump" onClick={() => ui.goTab(tab)}>
      {children}
      <Icon name="arrowRight" />
    </button>
  );
}

function CauseList({ views, ui }: { views: readonly FactView[]; ui: ReportUi }) {
  const groups = groupByCause(views);
  if (groups.length === 0) return <NotMeasured reason="정답 없음" />;
  return (
    <ul className="cause-list">
      {groups.map((group) => (
        <li key={group.cause}>
          <button type="button" className="cause-row" onClick={() => ui.goTab("loss", group.cause)}>
            <CauseTag cause={group.cause} />
            <span className="cause-row-count num">{group.facts.length}개</span>
            <span className="cause-row-facts">{group.facts.map((fact) => fact.label).join(", ")}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

function TopFindings({ result, ui }: Pick<TabProps, "result" | "ui">) {
  const report = result.static_check;
  if (!report) return <NotMeasured />;
  const entries = sortFindings(report.findings ?? []);
  if (entries.length === 0) return <p className="num">진단 0개</p>;
  return (
    <>
      <ol className="top-findings">
        {entries.slice(0, TOP_FINDINGS).map(({ id, finding }) => (
          <li key={id}>
            <SeverityBadge severity={finding.severity} />
            <p className="top-finding-message">{finding.message}</p>
            {finding.recommendation && <p className="top-finding-rx">{finding.recommendation}</p>}
          </li>
        ))}
      </ol>
      <Jump ui={ui} tab="loss">{`진단 ${entries.length}개 전체`}</Jump>
    </>
  );
}

function Effect({ result, ui }: Pick<TabProps, "result" | "ui">) {
  const comparison = result.comparison;
  if (!comparison) return <NotMeasured reason="개선 사본 없음" />;
  const before = pooledAdoption(comparison.before.adoption).rate;
  const after = pooledAdoption(comparison.after.adoption).rate;
  const accuracyTest = (comparison.tests ?? []).find((test) => test.metric === "accuracy");
  const rows = [
    { label: "인지 정확도", before: comparison.before.accuracy?.accuracy, after: comparison.after.accuracy?.accuracy },
    { label: "채택률", before, after },
  ];
  return (
    <>
      <ul className="effect-list">
        {rows.map((row) => (
          <li key={row.label}>
            <span className="effect-label">{row.label}</span>
            <Dumbbell label={row.label} before={row.before} after={row.after} />
            <BeforeAfter before={row.before} after={row.after} compared />
          </li>
        ))}
      </ul>
      <p className="effect-notes">
        <PassMark passed={comparison.improvement.invariance.passed} />
        <span>사실 불변 검사</span>
        {accuracyTest && <span className="num">인지 정확도 {formatPText(accuracyTest.p_value)}</span>}
      </p>
      <Jump ui={ui} tab="improvement">
        개선 효과
      </Jump>
    </>
  );
}

function NumbersTable({ result, views }: Pick<TabProps, "result" | "views">) {
  const rows = overviewNumbers(result, views);
  const compared = rows.some((item) => item.after !== null);
  return (
    <section className="numbers" aria-labelledby="numbers-title">
      <h2 id="numbers-title" className="sr-only">
        측정 수치
      </h2>
      <table className="numbers-table">
        <thead>
          <tr>
            <th scope="col">항목</th>
            <th scope="col">원본</th>
            {compared && <th scope="col">개선 후</th>}
            {compared && <th scope="col">McNemar</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((item) => (
            <tr key={item.label}>
              <th scope="row">{item.label}</th>
              <td className="num">{item.before}</td>
              {compared && <td className="num">{item.after ?? "-"}</td>}
              {compared && <td className="num">{item.test ?? "-"}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** 개요: 측정 수치 표, 글자가 줄어드는 과정, 정답이 사라지는 곳, 먼저 고칠 것, 고친 뒤의 변화. */
export function OverviewTab({ result, views, ui }: TabProps) {
  const stages = funnelStages(result.static_check?.metrics);
  return (
    <>
      <NumbersTable result={result} views={views} />
      <div className="overview-grid">
        <Section id="ov-funnel" title="글자가 줄어드는 과정">
          {stages.length === 0 ? (
            <NotMeasured reason="받은 글자 없음" />
          ) : (
            <FunnelMini stages={stages} />
          )}
          <Jump ui={ui} tab="loss">
            정보 손실
          </Jump>
        </Section>
        <Section id="ov-causes" title="정답 항목이 사라지는 곳">
          <CauseList views={views} ui={ui} />
        </Section>
        <Section id="ov-findings" title="먼저 고칠 것">
          <TopFindings result={result} ui={ui} />
        </Section>
        <Section id="ov-effect" title="고친 뒤의 변화">
          <Effect result={result} ui={ui} />
        </Section>
      </div>
    </>
  );
}
