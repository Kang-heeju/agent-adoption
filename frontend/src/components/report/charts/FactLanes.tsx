import type { FactCause } from "../../../api/analysisResult";
import type { FactView } from "../../../lib/facts";
import { STAGES } from "../../../lib/pipeline";
import { Icon } from "../../ui/Icon";
import { CauseTag } from "../parts/Badges";
import { ScoreShift } from "../parts/TrialPips";

interface Props {
  views: readonly FactView[];
  /** 강조할 원인. 다른 원인의 행은 흐리게 둔다. */
  cause: FactCause | null;
  selectedKey: string | null;
  compared: boolean;
  onSelect: (key: string) => void;
}

function ReachCells({ view }: { view: FactView }) {
  const reach = view.reach;
  if (!reach) {
    return (
      <td colSpan={STAGES.length} className="lane-unknown">
        위치 확인 안 됨
      </td>
    );
  }
  return (
    <>
      {STAGES.map((stage, i) => {
        const on = reach[i] === true;
        const asImage = i === 0 && !on && view.cause === "image_only";
        // 값이 앞·뒤 단계에도 있으면 진한 줄로 잇는다 (칸마다 자기 쪽 절반씩 그린다).
        const classes = [
          "lane-cell",
          on && reach[i - 1] === true ? "lane-in" : "",
          on && reach[i + 1] === true ? "lane-out" : "",
        ];
        return (
          <td key={stage.id} className={classes.filter(Boolean).join(" ")}>
            {asImage ? (
              <span className="lane-dot lane-image">
                <Icon name="image" />
              </span>
            ) : (
              <span className={on ? "lane-dot lane-on" : "lane-dot lane-off"} />
            )}
            <span className="sr-only">{asImage ? "이미지로만 보임" : on ? "있음" : "없음"}</span>
          </td>
        );
      })}
    </>
  );
}

/** 정답 항목마다 한 줄: 값이 네 단계 중 어디까지 살아남는지. */
export function FactLanes({ views, cause, selectedKey, compared, onSelect }: Props) {
  return (
    <div className="table-scroll">
      <table className="lanes">
        <thead>
          <tr>
            <th scope="col">정답 항목</th>
            {STAGES.map((stage, i) => (
              <th key={stage.id} scope="col" className="lane-col">
                <span className="lane-col-index" aria-hidden="true">
                  {i + 1}
                </span>
                {stage.short}
              </th>
            ))}
            <th scope="col">결과</th>
            <th scope="col">{compared ? "에이전트 답 (원본 → 개선 후)" : "에이전트 답"}</th>
          </tr>
        </thead>
        <tbody>
          {views.map((view) => {
            const selected = view.key === selectedKey;
            return (
              <tr
                key={view.key}
                className="lane-row"
                data-dimmed={cause !== null && view.cause !== cause}
                data-selected={selected}
                onClick={() => onSelect(view.key)}
              >
                <th scope="row">
                  <button type="button" className="row-button" aria-expanded={selected}>
                    {view.label}
                  </button>
                  {view.expected && <span className="lane-expected">{view.expected}</span>}
                </th>
                <ReachCells view={view} />
                <td>
                  <CauseTag cause={view.cause} />
                </td>
                <td>
                  <ScoreShift before={view.before} after={view.after} compared={compared} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
