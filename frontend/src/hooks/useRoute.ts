import { useCallback, useEffect, useState } from "react";
import { parseRoute, routeToSearch, type Route } from "../lib/route";

export function useRoute(): [Route, (next: Route) => void] {
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.search));

  useEffect(() => {
    const onPop = () => setRoute(parseRoute(window.location.search));
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = useCallback((next: Route) => {
    window.history.pushState(null, "", `${window.location.pathname}${routeToSearch(next)}`);
    setRoute(next);
    window.scrollTo?.(0, 0);
  }, []);

  return [route, navigate];
}
