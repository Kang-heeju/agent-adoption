import type { AdoptionReport } from "../api/analysisResult";
import type { AnalysisResult } from "../api/types";
import demo from "../fixtures/demoResult.json";
import { countBySeverity, factRows, pooledAdoption } from "./summary";

const result = demo as AnalysisResult;

function adoption(selected: number, trials: number): AdoptionReport {
  return {
    model: "m",
    query: `q${selected}`,
    trials,
    selected,
    visited: selected,
    adoption_rate: trials ? selected / trials : null,
    visit_rate: null,
  };
}

describe("summary", () => {
  it("채택률은 전체 시행 기준으로 합친다", () => {
    expect(pooledAdoption([adoption(1, 6), adoption(2, 4)])).toEqual({ selected: 3, trials: 10, rate: 0.3 });
    expect(pooledAdoption(undefined).rate).toBeNull();
  });

  it("진단을 심각도별로 센다", () => {
    expect(countBySeverity(result.static_check?.findings)).toEqual({ critical: 5, warning: 3, info: 1 });
    expect(countBySeverity(undefined)).toEqual({ critical: 0, warning: 0, info: 0 });
  });

  it("인지 정확도 항목을 정답 항목별로 묶고 이름·원인을 붙인다", () => {
    const rows = factRows(result.baseline?.accuracy, result.ground_truth?.facts, result.static_check?.fact_locations);
    expect(rows).toHaveLength(10);
    const sale = rows.find((row) => row.key === "sale_price");
    expect(sale).toMatchObject({ label: "판매가", expected: "89,000원", correct: 0, cause: "js_dependent" });
    expect(sale?.trials).toHaveLength(2);
    expect(rows.find((row) => row.key === "bluetooth_version")?.fromImage).toBe(true);
  });

  it("정답이 없으면 항목 키를 이름으로 쓴다", () => {
    const rows = factRows(
      { model: "m", trials: 1, accuracy: 1, items: [{ fact_key: "x", question: "?", expected: "1", correct: true }] },
      undefined,
      undefined,
    );
    expect(rows[0]).toMatchObject({ key: "x", label: "x", cause: null, correct: 1 });
  });

  it("측정이 없으면 빈 목록", () => {
    expect(factRows(null, undefined, undefined)).toEqual([]);
  });
});
