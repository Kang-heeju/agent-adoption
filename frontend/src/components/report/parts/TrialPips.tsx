import type { TrialScore } from "../../../lib/facts";
import { Icon } from "../../ui/Icon";
import { Tip } from "../../ui/Tip";

/** 이보다 시행이 많으면 점 대신 숫자만 보여준다. */
const MAX_PIPS = 12;

interface Props {
  score: TrialScore | null;
  /** 점 옆에 "맞힌 수/시행 수"를 적을지 */
  showCount?: boolean;
}

/** 시행마다 점 하나: 채운 점은 맞힘, 빈 점은 틀림. */
export function TrialPips({ score, showCount = true }: Props) {
  if (!score) return <span className="not-measured">측정 안 됨</span>;
  const count = `${score.correct}/${score.total}`;
  if (score.total > MAX_PIPS) return <span className="num">{count}</span>;
  return (
    <span className="pips-wrap">
      <span className="pips" role="img" aria-label={`${score.total}회 중 ${score.correct}회 맞힘`}>
        {score.trials.map((trial, i) => (
          <Tip
            key={trial.trial ?? i}
            className={trial.correct ? "pip pip-ok" : "pip pip-ng"}
            tip={`시행 ${i + 1}: ${trial.answered ?? "답 못 함"} (${trial.correct ? "맞음" : "틀림"})`}
          >
            <Icon name={trial.correct ? "check" : "cross"} />
          </Tip>
        ))}
      </span>
      {showCount && <span className="num pips-count">{count}</span>}
    </span>
  );
}

/** 원본 → 개선 후 채점 (0/2 → 2/2). */
export function ScoreShift({ before, after, compared }: { before: TrialScore | null; after: TrialScore | null; compared: boolean }) {
  if (!before && !after) return <span className="not-measured">측정 안 됨</span>;
  return (
    <span className="score-shift">
      <TrialPips score={before} />
      {compared && (
        <>
          <Icon name="arrowRight" className="shift-arrow" />
          <span className="sr-only">개선 후</span>
          <TrialPips score={after} />
        </>
      )}
    </span>
  );
}
