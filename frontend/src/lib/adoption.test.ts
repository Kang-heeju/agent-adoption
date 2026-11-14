import type { AnalysisResult } from "../api/types";
import demo from "../fixtures/demoResult.json";
import { minimalResult } from "../test/factories";
import { isSamePage, pooledVisit, queryViews, reportOf, shortUrl, trialState } from "./adoption";

const result = demo as AnalysisResult;

describe("adoption", () => {
  it("질의별로 원본과 개선 후 측정을 짝짓는다", () => {
    const views = queryViews(result);
    expect(views).toHaveLength(2);
    const first = views[0];
    if (!first) throw new Error("질의가 없습니다");
    expect(reportOf(first, "before")?.selected).toBe(1);
    expect(reportOf(first, "after")?.selected).toBe(3);
    expect(queryViews(minimalResult())).toEqual([]);
  });

  it("시행 상태: 추천, 열어 보기만, 열어 보지 않음", () => {
    const runs = result.baseline?.adoption?.[0]?.runs ?? [];
    expect(runs.map(trialState)).toEqual(["visited", "skipped", "adopted", "visited", "skipped", "visited"]);
  });

  it("방문률을 전체 시행 기준으로 합친다", () => {
    expect(pooledVisit(result.baseline?.adoption)).toEqual({ visited: 6, trials: 12, rate: 0.5 });
    expect(pooledVisit(undefined).rate).toBeNull();
  });

  it("URL을 줄이고 같은 페이지인지 본다", () => {
    expect(shortUrl("https://shop.example.com/products/ns-200?ref=1")).toBe("shop.example.com/products/ns-200");
    expect(shortUrl("https://shop.example.com/")).toBe("shop.example.com");
    expect(shortUrl("주소 아님")).toBe("주소 아님");
    expect(isSamePage("https://shop.example.com/p/1/", "https://shop.example.com/p/1?x=1")).toBe(true);
    expect(isSamePage("https://shop.example.com/p/1", "https://shop.example.com/p/2")).toBe(false);
  });
});
