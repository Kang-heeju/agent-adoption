import { jsonResponse, makeJob } from "../test/factories";
import { ApiError, createApiClient } from "./client";

describe("api client", () => {
  it("분석 요청을 POST하고 봉투에서 작업을 꺼낸다", async () => {
    const job = makeJob();
    const fetchFn = vi.fn().mockResolvedValue(jsonResponse({ success: true, data: job, error: null }, 202));
    const api = createApiClient(fetchFn);

    await expect(api.startAnalysis("https://shop.example.com/p/1")).resolves.toEqual(job);
    const [path, init] = fetchFn.mock.calls[0] as [string, RequestInit];
    expect(path).toBe("/api/analyses");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ url: "https://shop.example.com/p/1" });
  });

  it("서버 오류 메시지를 그대로 전한다", async () => {
    const fetchFn = vi
      .fn()
      .mockResolvedValue(jsonResponse({ success: false, data: null, error: "대기 중인 분석이 3개라 더 받을 수 없습니다." }, 429));
    const api = createApiClient(fetchFn);

    const error = await api.startAnalysis("https://a.example.com").catch((exc: unknown) => exc);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 429, message: "대기 중인 분석이 3개라 더 받을 수 없습니다." });
  });

  it("서버에 닿지 못하면 status 0", async () => {
    const api = createApiClient(vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(api.getJob("abc")).rejects.toMatchObject({ status: 0 });
  });

  it("JSON이 아닌 응답(프록시 오류 등)도 오류로 바꾼다", async () => {
    const api = createApiClient(vi.fn().mockResolvedValue(new Response("Bad Gateway", { status: 502 })));
    await expect(api.getJob("abc")).rejects.toMatchObject({ status: 502 });
  });

  it("작업 id를 경로에 넣을 때 인코딩한다", async () => {
    const fetchFn = vi.fn().mockResolvedValue(jsonResponse({ success: true, data: makeJob(), error: null }));
    await createApiClient(fetchFn).getJob("a/b");
    expect(fetchFn).toHaveBeenCalledWith("/api/analyses/a%2Fb", undefined);
  });

  it("결과 형식이 이상하면 거부한다", async () => {
    const fetchFn = vi.fn().mockResolvedValue(jsonResponse({ success: true, data: { foo: 1 }, error: null }));
    await expect(createApiClient(fetchFn).getResult("abc")).rejects.toBeInstanceOf(ApiError);
  });
});
