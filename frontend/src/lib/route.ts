// 주소의 쿼리로 화면을 고른다: ?job=<id> 진행·리포트, ?demo=1 예시 리포트, 그 외 URL 입력.
export type Route = { name: "home" } | { name: "demo" } | { name: "job"; jobId: string };

const JOB_ID = /^[A-Za-z0-9_-]{1,64}$/;

export function parseRoute(search: string): Route {
  const params = new URLSearchParams(search);
  if (params.get("demo") === "1") return { name: "demo" };
  const jobId = params.get("job");
  if (jobId && JOB_ID.test(jobId)) return { name: "job", jobId };
  return { name: "home" };
}

export function routeToSearch(route: Route): string {
  switch (route.name) {
    case "demo":
      return "?demo=1";
    case "job":
      return `?job=${encodeURIComponent(route.jobId)}`;
    case "home":
      return "";
  }
}
