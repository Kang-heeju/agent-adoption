"""Human-readable queries, arenas and adoption results."""

from agent_adoption.models import AdoptionReport, Arena, QuerySet


def describe_queries(query_set: QuerySet) -> list[str]:
    lines = [f"질의       : {len(query_set.queries)}개"]
    lines.extend(f"  - {query.text} (검색어: {query.search_text})" for query in query_set.queries)
    return lines


def describe_arena(arena: Arena) -> list[str]:
    collected = sum(page.snapshot_dir is not None for page in arena.competitors)
    searched = arena.search_terms or arena.query
    lines = [
        f"검색 결과  : '{searched}' → 경쟁 페이지 {len(arena.competitors)}개 "
        f"(수집 {collected}개, 제외 {len(arena.skipped)}개)"
    ]
    for page in arena.competitors:
        state = "" if page.snapshot_dir else f" · 수집 실패: {page.error}"
        lines.append(f"  {page.hit.position}. {page.hit.title[:50]} ({page.hit.url}){state}")
    return lines


def describe_adoption(report: AdoptionReport) -> list[str]:
    if report.adoption_rate is None or report.visit_rate is None:
        head = f"채택률     : 측정 못 함 · '{report.query}'"
    else:
        interval = (
            f" [95% CI {report.ci_low:.0%}-{report.ci_high:.0%}]"
            if report.ci_low is not None and report.ci_high is not None
            else ""
        )
        head = (
            f"채택률     : {report.adoption_rate:.0%} ({report.selected}/{report.trials}){interval}"
            f" · 방문률 {report.visit_rate:.0%} · '{report.query}'"
        )
    lines = [head]
    for run in report.runs:
        mark = "O" if run.adopted else "X"
        opened = len(run.opened)
        pick = run.recommended_url or "(추천 없음)"
        lines.append(
            f"  {mark} 시행 {run.trial + 1} · 우리 위치 {run.target_position} · "
            f"{opened}개 열람{' (우리 포함)' if run.visited else ''} · 추천 {pick}"
        )
    lines.extend(f"  오류: {error}" for error in report.errors)
    return lines
