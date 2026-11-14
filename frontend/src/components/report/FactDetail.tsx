import { useEffect, useRef } from "react";
import type { StaticFinding } from "../../api/analysisResult";
import { prescriptionFor, type FactView, type TrialScore } from "../../lib/facts";
import { CATEGORY_LABEL, CAUSE_EXPLAIN, FIX_TYPE_LABEL } from "../../lib/labels";
import { STAGES } from "../../lib/pipeline";
import { Icon } from "../ui/Icon";
import { CauseTag } from "./parts/Badges";

interface Props {
  view: FactView;
  findings: readonly StaticFinding[] | undefined;
  compared: boolean;
  onClose: () => void;
}

function Trials({ title, score }: { title: string; score: TrialScore | null }) {
  return (
    <div className="detail-trials">
      <h4>
        {title}
        {score && (
          <span className="detail-score num">
            {score.total}회 중 {score.correct}회 맞힘
          </span>
        )}
      </h4>
      {!score ? (
        <p className="not-measured">측정 안 됨</p>
      ) : (
        <ol>
          {score.trials.map((trial, i) => (
            <li key={trial.trial ?? i} className={trial.correct ? "trial-ok" : "trial-ng"}>
              <span className={trial.correct ? "pip pip-ok" : "pip pip-ng"}>
                <Icon name={trial.correct ? "check" : "cross"} />
              </span>
              <span className="sr-only">{trial.correct ? "맞음" : "틀림"}</span>
              {trial.answered ?? <span className="muted">답 못 함</span>}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function Path({ view }: { view: FactView }) {
  if (!view.reach) return <p className="not-measured">측정 안 됨: 위치를 확인하지 않았습니다</p>;
  return (
    <ol className="detail-path">
      {STAGES.map((stage, i) => {
        const on = view.reach?.[i] === true;
        return (
          <li key={stage.id} className={on ? "path-on" : "path-off"}>
            <span className={on ? "lane-dot lane-on" : "lane-dot lane-off"} aria-hidden="true" />
            {stage.label}
            <span className="path-state">{on ? "있음" : "없음"}</span>
          </li>
        );
      })}
    </ol>
  );
}

function Head({ view, onClose }: Pick<Props, "view" | "onClose">) {
  return (
    <header className="detail-head">
      <div>
        <p className="detail-tags">
          {view.category && <span className="tag">{CATEGORY_LABEL[view.category]}</span>}
          {view.fromImage && <span className="tag">이미지에서 읽은 정답</span>}
        </p>
        <h2>{view.label}</h2>
      </div>
      <button type="button" className="icon-button" aria-label="상세 닫기" onClick={onClose}>
        <Icon name="cross" />
      </button>
    </header>
  );
}

function AppliedFixes({ view }: { view: FactView }) {
  if (view.fixes.length === 0) return null;
  return (
    <section>
      <h3>이 항목에 적용한 수정</h3>
      <ul className="detail-fixes">
        {view.fixes.map((fix, i) => (
          <li key={`${fix.fix_type}-${i}`}>
            <strong>{FIX_TYPE_LABEL[fix.fix_type]}</strong>
            {fix.description}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** 정답 항목 하나의 상세: 질문, 정답, 전달 경로, 원인과 처방, 시행별 답, 적용한 수정. */
export function FactDetail({ view, findings, compared, onClose }: Props) {
  const panel = useRef<HTMLElement>(null);
  const prescription = prescriptionFor(view.cause, findings);

  useEffect(() => {
    panel.current?.focus({ preventScroll: true });
  }, [view.key]);

  return (
    <aside
      ref={panel}
      className="detail"
      aria-label={`${view.label} 상세`}
      tabIndex={-1}
      onKeyDown={(event) => {
        if (event.key === "Escape") onClose();
      }}
    >
      <Head view={view} onClose={onClose} />
      <dl className="detail-qa">
        <dt>질문</dt>
        <dd>{view.question ?? "-"}</dd>
        <dt>정답</dt>
        <dd className="detail-answer">{view.expected ?? "-"}</dd>
      </dl>
      <section>
        <h3>값이 전달되는 경로</h3>
        <Path view={view} />
        <p className="detail-cause">
          <CauseTag cause={view.cause} />
        </p>
        {view.cause && <p>{CAUSE_EXPLAIN[view.cause]}</p>}
      </section>
      {prescription && (
        <section className="detail-rx">
          <h3>처방</h3>
          <p>{prescription}</p>
        </section>
      )}
      <section>
        <h3>에이전트의 답</h3>
        <Trials title="원본" score={view.before} />
        {compared && <Trials title="개선 후" score={view.after} />}
      </section>
      <AppliedFixes view={view} />
    </aside>
  );
}
