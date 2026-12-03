import { formatChars } from "../../../lib/format";
import { CAUSE_LABEL } from "../../../lib/labels";
import { funnelStages } from "../../../lib/pipeline";
import { FactLanes } from "../charts/FactLanes";
import { Funnel } from "../charts/Funnel";
import { CauseFilter } from "../parts/CauseFilter";
import { Checklist } from "../parts/Checklist";
import { FetchAlert } from "../parts/FetchAlert";
import { Findings } from "../parts/Findings";
import { NotMeasured, Section } from "../parts/Section";
import type { TabProps } from "./types";

function limitText(result: TabProps["result"]): string {
  const webfetch = result.snapshot.webfetch;
  // 차단된 페이지에서는 받은 것이 상품 페이지가 아니라 차단 안내문이다: 그 길이를 변환 결과로 적지 않는다.
  if (!webfetch || !result.static_check?.metrics) return "측정 안 됨";
  const cut = webfetch.truncated ? "잘림" : "잘리지 않음";
  return `${formatChars(webfetch.max_chars)} (변환 결과 ${formatChars(webfetch.original_chars)}, ${cut})`;
}

function FunnelSection({ result, views, ui }: TabProps) {
  const stages = funnelStages(result.static_check?.metrics);
  return (
    <Section
      id="funnel"
      title="정보가 사라지는 지점"
      description="AI 에이전트는 대부분 JavaScript를 실행하지 않고, 원본 HTML을 마크다운으로 바꿔 앞부분만 읽습니다. 사라지는 정답을 누르면 아래 표에서 그 항목이 강조됩니다. 글자 수는 공백 제외."
    >
      <FetchAlert raw={result.snapshot.raw} />
      {stages.length === 0 ? (
        <NotMeasured reason="에이전트가 페이지를 받지 못해 글자 수를 재지 못했습니다" />
      ) : (
        <Funnel stages={stages} views={views} cause={ui.cause} onCause={ui.setCause} />
      )}
      <dl className="meta">
        <dt>HTTP 상태</dt>
        <dd>{result.snapshot.raw.status_code ?? "응답 없음"}</dd>
        <dt>길이 제한</dt>
        <dd>{limitText(result)}</dd>
      </dl>
    </Section>
  );
}

function LanesSection({ views, ui }: Pick<TabProps, "views" | "ui">) {
  const located = views.filter((view) => view.cause !== null);
  const highlighted = ui.cause ? located.filter((view) => view.cause === ui.cause).length : 0;
  return (
    <Section
      id="lanes"
      title="정답 항목 추적"
      description="정답 값이 각 단계의 글자 안에 있는지 찾았습니다. 검은 띠는 있음, 빗금은 없음이고, 띠가 끊기는 곳이 값이 사라진 단계입니다. 항목을 누르면 상세가 열립니다."
    >
      {located.length === 0 ? (
        <NotMeasured reason="정답이 없어 항목별 위치를 확인하지 않았습니다" />
      ) : (
        <>
          <div className="filter-row">
            <CauseFilter views={located} cause={ui.cause} onChange={ui.setCause} />
            <p className="filter-status" role="status">
              {ui.cause ? `${CAUSE_LABEL[ui.cause]} ${highlighted}개 강조 중` : ""}
            </p>
          </div>
          <FactLanes
            views={located}
            cause={ui.cause}
            selectedKey={ui.selectedKey}
            compared={ui.compared}
            onSelect={ui.selectFact}
          />
        </>
      )}
    </Section>
  );
}

/** 정보 손실: 깔때기, 정답 항목 추적, 진단과 처방, 기본 점검. */
export function LossTab({ result, views, ui }: TabProps) {
  const report = result.static_check;
  return (
    <>
      <FunnelSection result={result} views={views} ui={ui} />
      <LanesSection views={views} ui={ui} />
      <Section
        id="findings"
        title="진단과 처방"
        description="정보가 사라지는 지점과 기본 점검에서 나온 문제입니다. 항목을 누르면 근거와 처방이 펼쳐집니다."
      >
        {report ? <Findings findings={report.findings ?? []} /> : <NotMeasured />}
      </Section>
      <Section id="checklist" title="기본 점검" description="에이전트가 받는 원본 HTML 기준으로 확인했습니다.">
        {report ? <Checklist items={report.checklist ?? []} /> : <NotMeasured />}
      </Section>
    </>
  );
}
