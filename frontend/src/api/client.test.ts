import { jsonResponse, makeJob } from "../test/factories";
import { ApiError, createApiClient, watchUnauthorized } from "./client";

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

  it("접근 코드가 있으면 모든 요청에 Authorization 헤더로 보낸다", async () => {
    const fetchFn = vi.fn(() => Promise.resolve(jsonResponse({ success: true, data: makeJob(), error: null })));
    const api = createApiClient(fetchFn, () => "open-sesame");

    await api.getJob("abc");
    await api.startAnalysis("https://shop.example.com/p/1");
    const [[, read], [, start]] = fetchFn.mock.calls as unknown as [[string, RequestInit], [string, RequestInit]];
    expect(read.headers).toEqual({ Authorization: "Bearer open-sesame" });
    expect(start.headers).toEqual({ "Content-Type": "application/json", Authorization: "Bearer open-sesame" });
  });

  it("401이면 알리고 오류는 그대로 던진다", async () => {
    const refused = new ApiError(401, "접근 코드가 필요합니다.");
    const onUnauthorized = vi.fn();
    const api = watchUnauthorized(
      {
        startAnalysis: vi.fn().mockRejectedValue(refused),
        getJob: vi.fn().mockRejectedValue(new ApiError(404, "없는 분석입니다.")),
        getResult: vi.fn().mockRejectedValue(refused),
      },
      onUnauthorized,
    );

    await expect(api.getJob("abc")).rejects.toMatchObject({ status: 404 });
    expect(onUnauthorized).not.toHaveBeenCalled();
    await expect(api.startAnalysis("https://shop.example.com")).rejects.toBe(refused);
    await expect(api.getResult("abc")).rejects.toBe(refused);
    expect(onUnauthorized).toHaveBeenCalledTimes(2);
  });
});
