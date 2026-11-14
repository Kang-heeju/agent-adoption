import type { ReactNode } from "react";
import type { AnalysisResult } from "../../api/types";
import { deliveryCount, type FactView } from "../../lib/facts";
import { formatChars, formatPercent, NOT_MEASURED, ratio } from "../../lib/format";
import { pooledAdoption } from "../../lib/summary";
import { Dumbbell } from "./charts/Dumbbell";
import { RateMeter } from "./charts/RateMeter";
import { BeforeAfter } from "./parts/BeforeAfter";
import type { ReportUi, TabId } from "./reportUi";

interface TileProps {
  label: string;
  tab: TabId;
  value: ReactNode;
  note?: string;
  visual?: ReactNode;
  onOpen: (tab: TabId) => void;
}

/** 핵심 지표 하나. 누르면 그 지표를 자세히 보는 탭으로 간다. */
function Tile({ label, tab, value, note, visual, onOpen }: TileProps) {
  return (
    <li className="kpi">
      <button type="button" className="kpi-button" onClick={() => onOpen(tab)}>
        <span className="kpi-label">{label}</span>
        <span className="kpi-value">{value}</span>
        <span className="kpi-visual">{visual}</span>
        <span className="kpi-note">{note ?? ""}</span>
      </button>
    </li>
  );
}

function rateVisual(label: string, before: number | null | undefined, after: number | null | undefined, compared: boolean) {
  if (before === null || before === undefined) return null;
  return compared ? <Dumbbell label={label} before={before} after={after} /> : <RateMeter label={label} rate={before} plain />;
}

function accuracyNote(items: readonly { correct: boolean }[] | undefined): string | undefined {
  if (!items || items.length === 0) return undefined;
  return `정답 ${items.filter((item) => item.correct).length}/${items.length}`;
}

function DeliveryDots({ delivered, located }: { delivered: number; located: number }) {
  if (located > 16) return <RateMeter label="전달되는 정답" rate={delivered / located} plain />;
  return (
    <span className="unit-dots" aria-hidden="true">
      {Array.from({ length: located }, (_, i) => (
        <span key={i} className={i < delivered ? "unit-dot unit-on" : "unit-dot"} />
      ))}
    </span>
  );
}

interface Props {
  result: AnalysisResult;
  views: readonly FactView[];
  ui: ReportUi;
}

/** 탭 위에 늘 보이는 핵심 지표 줄. 전후 값이 있으면 원본 → 개선 후. */
export function KpiRow({ result, views, ui }: Props) {
  const metrics = result.static_check?.metrics;
  const share = ratio(metrics?.webfetch_chars, metrics?.rendered_text_chars);
  const { delivered, located } = deliveryCount(views);
  const after = result.comparison?.after;
  const accuracy = result.baseline?.accuracy?.accuracy;
  const adoption = pooledAdoption(result.baseline?.adoption);
  const adoptionAfter = pooledAdoption(after?.adoption);
  const open = (tab: TabId) => ui.goTab(tab);

  return (
    <ul className="kpi-row" aria-label="핵심 지표">
      <Tile
        label="에이전트가 받는 글자"
        tab="loss"
        onOpen={open}
        value={share === null && metrics ? formatChars(metrics.webfetch_chars) : formatPercent(share)}
        note={
          share === null
            ? undefined
            : `화면 ${formatChars(metrics?.rendered_text_chars)} 중 ${formatChars(metrics?.webfetch_chars)}`
        }
        visual={share === null ? null : <RateMeter label="화면 대비 에이전트가 받는 글자" rate={share} plain />}
      />
      <Tile
        label="전달되는 정답 항목"
        tab="loss"
        onOpen={open}
        value={located === 0 ? NOT_MEASURED : `${delivered}/${located}`}
        note={located === 0 ? undefined : `누락 ${located - delivered}개`}
        visual={located === 0 ? null : <DeliveryDots delivered={delivered} located={located} />}
      />
      <Tile
        label="인지 정확도"
        tab="accuracy"
        onOpen={open}
        value={<BeforeAfter before={accuracy} after={after?.accuracy?.accuracy} compared={ui.compared} />}
        note={accuracyNote(result.baseline?.accuracy?.items)}
        visual={rateVisual("인지 정확도", accuracy, after?.accuracy?.accuracy, ui.compared)}
      />
      <Tile
        label="채택률"
        tab="adoption"
        onOpen={open}
        value={<BeforeAfter before={adoption.rate} after={adoptionAfter.rate} compared={ui.compared} />}
        note={adoption.trials > 0 ? `추천 ${adoption.selected}/${adoption.trials}회` : undefined}
        visual={rateVisual("채택률", adoption.rate, adoptionAfter.rate, ui.compared)}
      />
    </ul>
  );
}
