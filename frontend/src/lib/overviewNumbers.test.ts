import type { AnalysisResult } from "../api/types";
import demo from "../fixtures/demoResult.json";
import { minimalResult } from "../test/factories";
import { factViews } from "./facts";
import { overviewNumbers } from "./overviewNumbers";

const result = demo as AnalysisResult;

describe("overviewNumbers", () => {
  it("응답, 글자, 정답, 정확도, 채택을 개수와 비율로, 전후와 p값까지 낸다", () => {
    expect(overviewNumbers(result, factViews(result))).toEqual([
      { label: "원본 응답", before: "HTTP 200 · 284,310바이트", after: null, test: null },
      { label: "받는 글자 / 화면 글자", before: "3,980 / 12,480자 (32%)", after: null, test: null },
      { label: "전달되는 정답", before: "4/10", after: null, test: null },
      { label: "인지 정확도", before: "7/20 (35%)", after: "19/20 (95%)", test: "p < 0.001" },
      { label: "채택", before: "1/12 (8%)", after: "4/12 (33%)", test: "p = 0.500, p = 1.000" },
    ]);
  });

  it("차단되면 상태 코드와 사유만, 측정이 없으면 그 줄을 뺀다", () => {
    expect(overviewNumbers(minimalResult(), [])).toEqual([
      { label: "원본 응답", before: "HTTP 403 · 차단 (HTTP 403)", after: null, test: null },
    ]);
  });

  it("요청이 실패하면 오류를, 화면 글자가 없으면 받는 글자만 쓴다", () => {
    const failed: AnalysisResult = {
      ...result,
      snapshot: { ...result.snapshot, raw: { ...result.snapshot.raw, status_code: null, error: "timeout" } },
      static_check: { metrics: { raw_text_chars: 0, converted_chars: 0, webfetch_chars: 0, rendered_text_chars: null } },
      baseline: null,
      comparison: null,
    };
    expect(overviewNumbers(failed, [])).toEqual([
      { label: "원본 응답", before: "실패 (timeout)", after: null, test: null },
      { label: "받는 글자", before: "0자", after: null, test: null },
    ]);
  });
});
