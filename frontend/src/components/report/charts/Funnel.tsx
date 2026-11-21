import { Fragment } from "react";
import type { FactCause } from "../../../api/analysisResult";
import type { FactView } from "../../../lib/facts";
import { formatCharDelta, formatChars, formatPercent, toCssPercent } from "../../../lib/format";
import { CAUSE_LABEL } from "../../../lib/labels";
import { DROPS, dropDelta, type DropDef, type FunnelStage } from "../../../lib/pipeline";
import { Icon } from "../../ui/Icon";
import { Tip } from "../../ui/Tip";

interface Props {
  stages: readonly FunnelStage[];
  views: readonly FactView[];
  /** 지금 강조 중인 원인 */
  cause: FactCause | null;
  onCause: (cause: FactCause | null) => void;
}

/** 첫 단계(화면) 막대 끝까지 가운데 이 단계에서 비는 폭. 화면보다 긴 단계는 0. */
function lostWidth(stages: readonly FunnelStage[], stage: FunnelStage): number {
  return Math.max(0, (stages[0]?.width ?? 0) - stage.width);
}

interface StageProps {
  stage: FunnelStage;
  index: number;
  last: boolean;
  lost: number;
}

function StageRow({ stage, index, last, lost }: StageProps) {
  const share = stage.share === null ? null : `화면의 ${formatPercent(stage.share)}`;
  const reading = [formatChars(stage.chars), share].filter((part) => part !== null).join(", ");
  return (
    <li className={last ? "funnel-stage funnel-final" : "funnel-stage"}>
      <span className="funnel-index" aria-hidden="true">
        {index + 1}
      </span>
      <span className="funnel-name">
        {stage.label}
        <span className="funnel-hint">{stage.hint}</span>
      </span>
      <Tip
        className="funnel-track"
        align="start"
        label={`${stage.label} ${reading}`}
        tip={
          <>
            <strong>{formatChars(stage.chars)}</strong>
            <span>{stage.label}</span>
            {share && <span>{share}</span>}
          </>
        }
      >
        <span className="funnel-bar" style={{ width: toCssPercent(stage.width), animationDelay: `${index * 90}ms` }} />
        {lost > 0 && <span className="funnel-lost" style={{ width: toCssPercent(lost) }} />}
      </Tip>
      <span className="funnel-value num">{formatChars(stage.chars)}</span>
      <span className="funnel-share num">{stage.share === null ? "" : formatPercent(stage.share)}</span>
    </li>
  );
}

interface DropProps extends Pick<Props, "views" | "cause" | "onCause"> {
  drop: DropDef;
  delta: number | null;
}

function DropRow({ drop, delta, views, cause, onCause }: DropProps) {
  const groups = drop.causes
    .map((item) => ({ cause: item, facts: views.filter((view) => view.cause === item) }))
    .filter((group) => group.facts.length > 0);
  const located = views.some((view) => view.cause !== null);
  return (
    <li className="funnel-drop">
      <Icon name="arrowDown" className="funnel-arrow" />
      <div className="funnel-drop-body">
        <p className="funnel-reason">
          {drop.reason}
          {delta !== null && <span className="funnel-delta num">{formatCharDelta(delta)}</span>}
        </p>
        {groups.map((group) => (
          <button
            key={group.cause}
            type="button"
            className="loss-button"
            aria-pressed={cause === group.cause}
            onClick={() => onCause(cause === group.cause ? null : group.cause)}
          >
            <span className="loss-count">
              {CAUSE_LABEL[group.cause]}: 정답 {group.facts.length}개
            </span>
            <span className="loss-facts">{group.facts.map((fact) => fact.label).join(", ")}</span>
          </button>
        ))}
        {located && groups.length === 0 && <p className="funnel-none">여기서 사라지는 정답 없음</p>}
      </div>
    </li>
  );
}

/** 글자 수가 단계마다 줄어드는 모습과, 단계 사이에서 사라지는 정답 항목. */
export function Funnel({ stages, views, cause, onCause }: Props) {
  return (
    <ol className="funnel">
      {stages.map((stage, index) => {
        const drop = DROPS.find((item) => item.after === stage.id);
        return (
          <Fragment key={stage.id}>
            <StageRow stage={stage} index={index} last={index === stages.length - 1} lost={lostWidth(stages, stage)} />
            {drop && (
              <DropRow drop={drop} delta={dropDelta(stages, stage.id)} views={views} cause={cause} onCause={onCause} />
            )}
          </Fragment>
        );
      })}
    </ol>
  );
}

/** 개요·입력 화면용 작은 깔때기: 막대와 글자 수만. */
export function FunnelMini({ stages }: { stages: readonly FunnelStage[] }) {
  return (
    <ol className="funnel-mini">
      {stages.map((stage, index) => (
        <li key={stage.id} className={index === stages.length - 1 ? "funnel-final" : undefined}>
          <span className="funnel-mini-name">{stage.label}</span>
          <span className="funnel-track">
            <span className="funnel-bar" style={{ width: toCssPercent(stage.width), animationDelay: `${index * 90}ms` }} />
            {lostWidth(stages, stage) > 0 && (
              <span className="funnel-lost" style={{ width: toCssPercent(lostWidth(stages, stage)) }} />
            )}
          </span>
          <span className="funnel-value num">{formatChars(stage.chars)}</span>
        </li>
      ))}
    </ol>
  );
}
