import type { AppliedFix, Improvement, InvarianceReport, PairedTest } from "../../../api/analysisResult";
import type { FactView } from "../../../lib/facts";
import { formatChars, formatPText, markdownNote } from "../../../lib/format";
import { FIX_TYPE_LABEL, METRIC_LABEL } from "../../../lib/labels";
import { Dumbbell, PercentAxis } from "../charts/Dumbbell";
import { PassMark } from "../parts/Badges";
import { BeforeAfter } from "../parts/BeforeAfter";
import { NotMeasured, Section } from "../parts/Section";
import type { ReportUi } from "../reportUi";
import type { TabProps } from "./types";

const SIGNIFICANCE_LEVEL = 0.05;

const INVARIANCE_FIELDS: { key: keyof Omit<InvarianceReport, "passed">; label: string }[] = [
  { key: "added_numbers", label: "추가된 숫자" },
  { key: "removed_numbers", label: "사라진 숫자" },
  { key: "changed_values", label: "바뀐 정답 값" },
  { key: "injections", label: "지시문 삽입" },
  { key: "hype", label: "과장 표현" },
  { key: "hidden_texts", label: "숨긴 텍스트" },
];

function Invariance({ report }: { report: InvarianceReport }) {
  const problems = INVARIANCE_FIELDS.filter(({ key }) => (report[key] ?? []).length > 0);
  return (
    <div className={report.passed ? "alert alert-ok" : "alert alert-error"}>
      <p className="invariance-head">
        <PassMark passed={report.passed} />
        {report.passed ? "가격·스펙 등 사실 값은 바뀌지 않았습니다." : "사본에서 사실 값이 달라졌습니다."}
      </p>
      {problems.length > 0 && (
        <ul>
          {problems.map(({ key, label }) => (
            <li key={key}>
              {label}: {(report[key] ?? []).join(", ")}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function scoreText(view: FactView): string {
  const before = view.before ? `${view.before.correct}/${view.before.total}` : "측정 안 됨";
  const after = view.after ? `${view.after.correct}/${view.after.total}` : "측정 안 됨";
  return `${before} → ${after}`;
}

function FixItem({ fix, views, ui }: { fix: AppliedFix; views: readonly FactView[]; ui: ReportUi }) {
  const targets = views.filter((view) => (fix.fact_keys ?? []).includes(view.key));
  return (
    <li className="fix">
      <p className="fix-head">
        <strong>{FIX_TYPE_LABEL[fix.fix_type]}</strong>
        {(fix.inserted_chars ?? 0) > 0 && <span className="fix-chars num">+{formatChars(fix.inserted_chars)}</span>}
      </p>
      <p>{fix.description}</p>
      {targets.length > 0 && (
        <ul className="fix-facts" aria-label="이 수정이 겨냥한 정답 항목">
          {targets.map((view) => (
            <li key={view.key}>
              <button
                type="button"
                className="fact-chip"
                aria-expanded={view.key === ui.selectedKey}
                onClick={() => ui.selectFact(view.key)}
              >
                {view.label}
                <span className="fact-chip-score num">{scoreText(view)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

function TestRow({ test }: { test: PairedTest }) {
  const label = METRIC_LABEL[test.metric] ?? test.metric;
  const significant = test.p_value !== null && test.p_value < SIGNIFICANCE_LEVEL;
  // 바뀐 짝이 하나도 없으면 "우연일 수 있는 차이"가 아니라 차이가 없는 것이다.
  const unchanged = test.improved === 0 && test.worsened === 0;
  return (
    <li className="test-row">
      <p className="test-name">
        {label}
        {test.query && <span className="test-query">{test.query}</span>}
      </p>
      <Dumbbell label={test.query ? `${label} (${test.query})` : label} before={test.before_rate} after={test.after_rate} />
      <p className="test-values">
        <BeforeAfter before={test.before_rate} after={test.after_rate} compared />
      </p>
      <p className="test-flips num">
        좋아짐 {test.improved}, 나빠짐 {test.worsened}
        <span className="muted"> ({test.pairs}쌍)</span>
      </p>
      <p className="test-p num">
        {formatPText(test.p_value)}
        {test.p_value !== null && (
          <span className={significant ? "test-verdict significant" : "test-verdict"}>
            {significant ? "유의한 차이" : unchanged ? "차이 없음" : "우연일 수 있음"}
          </span>
        )}
      </p>
    </li>
  );
}

function FixesSection({
  improvement,
  truncated,
  views,
  ui,
}: {
  improvement: Improvement;
  truncated: boolean;
  views: readonly FactView[];
  ui: ReportUi;
}) {
  const fixes = improvement.fixes ?? [];
  const skipped = improvement.skipped ?? [];
  const chars = markdownNote(improvement.webfetch_chars_before, improvement.webfetch_chars_after, truncated);
  return (
    <Section
      id="fixes"
      title="적용한 수정"
      description={`실제 사이트가 아니라 저장해 둔 사본에 적용했습니다. ${chars}`}
    >
      {fixes.length === 0 ? (
        <p className="muted">적용한 수정이 없습니다.</p>
      ) : (
        <ul className="fixes">
          {fixes.map((fix, i) => (
            <FixItem key={`${fix.fix_type}-${i}`} fix={fix} views={views} ui={ui} />
          ))}
        </ul>
      )}
      {skipped.length > 0 && (
        <>
          <h3>건너뛴 수정</h3>
          <ul className="skipped">
            {skipped.map((fix, i) => (
              <li key={`${fix.fix_type}-${i}`}>
                <strong>{FIX_TYPE_LABEL[fix.fix_type]}</strong>
                {fix.reason}
              </li>
            ))}
          </ul>
        </>
      )}
    </Section>
  );
}

function TestsSection({ tests }: { tests: readonly PairedTest[] }) {
  return (
    <Section
      id="tests"
      title="같은 조건으로 다시 잰 결과"
      description="원본과 개선 사본을 같은 질문, 같은 시행끼리 짝지어 비교했습니다 (McNemar 정확 검정). 회색 점은 원본, 파란 점은 개선 후입니다."
    >
      {tests.length === 0 ? (
        <p className="muted">검정 결과 없음</p>
      ) : (
        <>
          <div className="test-axis">
            <PercentAxis />
          </div>
          <ul className="tests">
            {tests.map((test, i) => (
              <TestRow key={`${test.metric}-${test.query ?? ""}-${i}`} test={test} />
            ))}
          </ul>
        </>
      )}
      <p className="muted footnote">
        p값은 이만한 차이가 우연히 나올 확률입니다. 0.05보다 작으면 우연으로 보기 어려운 차이(유의한 차이)로
        봅니다. 시행 수가 적으면 차이가 커도 p값이 클 수 있습니다.
      </p>
    </Section>
  );
}

/** 개선 효과: 사실 불변 검사, 적용한 수정, 같은 조건으로 다시 잰 결과. */
export function ImprovementTab({ result, views, ui }: TabProps) {
  const comparison = result.comparison;
  if (!comparison) {
    return (
      <Section id="improvement" title="개선 효과" description="표현만 고친 사본을 같은 조건으로 다시 재서 원본과 비교합니다.">
        <NotMeasured reason="개선 사본을 만들어 다시 재지 않았습니다" />
        <button type="button" className="text-button" onClick={() => ui.goTab("loss")}>
          정보 손실 탭에서 진단과 처방 보기
        </button>
      </Section>
    );
  }
  return (
    <>
      <Section
        id="invariance"
        title="사실 불변 검사"
        description="수정은 표현만 바꿉니다. 가격·스펙 같은 사실 값이 달라진 사본은 실패로 처리합니다."
      >
        <Invariance report={comparison.improvement.invariance} />
      </Section>
      <FixesSection
        improvement={comparison.improvement}
        truncated={result.snapshot.webfetch?.truncated === true}
        views={views}
        ui={ui}
      />
      <TestsSection tests={comparison.tests ?? []} />
    </>
  );
}
