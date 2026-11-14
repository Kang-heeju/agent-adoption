import type { AnalysisResult } from "../api/types";
import demo from "../fixtures/demoResult.json";
import { minimalResult } from "../test/factories";
import { accuracyByCause, deliveryCount, distinctAnswers, factViews, groupByCause, prescriptionFor } from "./facts";

const result = demo as AnalysisResult;
const views = factViews(result);

describe("facts", () => {
  it("정답, 위치, 전후 채점, 수정을 항목별로 모은다", () => {
    expect(views).toHaveLength(10);
    const sale = views.find((view) => view.key === "sale_price");
    expect(sale).toMatchObject({
      label: "판매가",
      category: "price",
      expected: "89,000원",
      cause: "js_dependent",
      reach: [true, false, false, false],
    });
    expect(sale?.before).toMatchObject({ correct: 0, total: 2 });
    expect(sale?.after).toMatchObject({ correct: 2, total: 2 });
    expect(sale?.fixes.map((fix) => fix.fix_type)).toEqual(["text_for_hidden"]);
    expect(views.find((view) => view.key === "product_name")?.fixes).toEqual([]);
  });

  it("원인별로 묶고 전달된 수를 센다", () => {
    expect(groupByCause(views).map((group) => [group.cause, group.facts.length])).toEqual([
      ["delivered", 4],
      ["js_dependent", 2],
      ["image_only", 2],
      ["lost_in_conversion", 1],
      ["truncated", 1],
    ]);
    expect(deliveryCount(views)).toEqual({ delivered: 4, located: 10 });
  });

  it("원인별 정답률: 전달된 항목은 맞히고 사라진 항목은 틀린다", () => {
    const before = accuracyByCause(views, "before");
    expect(before.find((row) => row.cause === "delivered")).toMatchObject({ correct: 7, total: 8 });
    expect(before.find((row) => row.cause === "js_dependent")).toMatchObject({ correct: 0, total: 4, rate: 0 });
    expect(accuracyByCause(views, "after").find((row) => row.cause === "truncated")?.rate).toBe(0.5);
  });

  it("처방은 같은 원인의 진단에서 찾고, 없으면 기본 처방을 쓴다", () => {
    const findings = result.static_check?.findings;
    expect(prescriptionFor("image_only", findings)).toContain("이미지 alt");
    expect(prescriptionFor("js_dependent", [])).toBe("서버 렌더링이나 정적 HTML로 원본에 값을 넣으세요.");
    expect(prescriptionFor("delivered", findings)).toBeNull();
    expect(prescriptionFor(null, findings)).toBeNull();
  });

  it("시행의 답을 중복 없이 모은다", () => {
    const bluetooth = views.find((view) => view.key === "bluetooth_version");
    expect(distinctAnswers(bluetooth?.before ?? null)).toEqual(["5.0", null]);
    expect(distinctAnswers(null)).toEqual([]);
  });

  it("측정이 없는 결과에서는 빈 목록", () => {
    expect(factViews(minimalResult())).toEqual([]);
  });
});
