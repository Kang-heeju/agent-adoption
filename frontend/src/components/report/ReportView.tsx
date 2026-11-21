import { useEffect, useMemo, useRef } from "react";
import type { AnalysisResult } from "../../api/types";
import { factViews } from "../../lib/facts";
import { revealAboveSheet, SHEET_QUERY } from "../../lib/sheet";
import { panelId, tabId, Tabs, type TabItem } from "../ui/Tabs";
import { FactDetail } from "./FactDetail";
import { KpiRow } from "./KpiRow";
import { ReportHeader } from "./ReportHeader";
import { useReportUi, type TabId } from "./reportUi";
import { AccuracyTab } from "./tabs/AccuracyTab";
import { AdoptionTab } from "./tabs/AdoptionTab";
import { ImprovementTab } from "./tabs/ImprovementTab";
import { LossTab } from "./tabs/LossTab";
import { OverviewTab } from "./tabs/OverviewTab";
import type { TabProps } from "./tabs/types";

const TABS: readonly TabItem<TabId>[] = [
  { id: "overview", label: "개요" },
  { id: "loss", label: "정보 손실" },
  { id: "accuracy", label: "인지 정확도" },
  { id: "adoption", label: "채택률" },
  { id: "improvement", label: "개선 효과" },
];

const TAB_PREFIX = "report";

function TabContent(props: TabProps) {
  switch (props.ui.tab) {
    case "overview":
      return <OverviewTab {...props} />;
    case "loss":
      return <LossTab {...props} />;
    case "accuracy":
      return <AccuracyTab {...props} />;
    case "adoption":
      return <AdoptionTab {...props} />;
    case "improvement":
      return <ImprovementTab {...props} />;
  }
}

/** 진단 대시보드: 핵심 지표 줄, 탭, 정답 항목 상세 패널. */
export function ReportView({ result, demo = false }: { result: AnalysisResult; demo?: boolean }) {
  const compared = result.comparison !== null && result.comparison !== undefined;
  const ui = useReportUi(compared);
  const views = useMemo(() => factViews(result), [result]);
  const selected = views.find((view) => view.key === ui.selectedKey) ?? null;
  const body = useRef<HTMLDivElement>(null);

  // 아래로 내려간 채 탭을 바꾸면 새 탭의 처음부터 보이게 올린다.
  useEffect(() => {
    const node = body.current;
    if (node && node.getBoundingClientRect().top < 0) node.scrollIntoView?.({ block: "start" });
  }, [ui.tab]);

  // 좁은 화면에서 상세 시트가 고른 줄을 가리면 그 줄을 시트 위로 올린다.
  useEffect(() => {
    const node = body.current;
    if (!node || !ui.selectedKey || !window.matchMedia?.(SHEET_QUERY).matches) return;
    revealAboveSheet(
      node.querySelector<HTMLElement>('[data-selected="true"], .fact-chip[aria-expanded="true"]'),
      node.querySelector<HTMLElement>(".detail"),
    );
  }, [ui.selectedKey]);

  return (
    <article className="report">
      <ReportHeader result={result} demo={demo} />
      <KpiRow result={result} views={views} ui={ui} />
      <Tabs label="리포트 구역" idPrefix={TAB_PREFIX} items={TABS} active={ui.tab} onChange={(tab) => ui.goTab(tab)} />
      <div ref={body} className={selected ? "report-body with-detail" : "report-body"}>
        <div
          className="tab-panel"
          role="tabpanel"
          id={panelId(TAB_PREFIX, ui.tab)}
          aria-labelledby={tabId(TAB_PREFIX, ui.tab)}
          tabIndex={0}
        >
          <TabContent result={result} views={views} ui={ui} />
        </div>
        {selected && (
          <FactDetail
            view={selected}
            findings={result.static_check?.findings}
            compared={compared}
            onClose={() => ui.selectFact(null)}
          />
        )}
      </div>
    </article>
  );
}
