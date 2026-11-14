import { parseRoute, routeToSearch } from "./route";

describe("route", () => {
  it("쿼리로 화면을 고른다", () => {
    expect(parseRoute("?demo=1")).toEqual({ name: "demo" });
    expect(parseRoute("?job=abc123")).toEqual({ name: "job", jobId: "abc123" });
    expect(parseRoute("")).toEqual({ name: "home" });
  });

  it("이상한 작업 id는 무시한다", () => {
    expect(parseRoute("?job=../../etc")).toEqual({ name: "home" });
    expect(parseRoute(`?job=${"a".repeat(65)}`)).toEqual({ name: "home" });
  });

  it("다시 쿼리로 바꾼다", () => {
    expect(routeToSearch({ name: "job", jobId: "abc" })).toBe("?job=abc");
    expect(routeToSearch({ name: "demo" })).toBe("?demo=1");
    expect(routeToSearch({ name: "home" })).toBe("");
  });
});
