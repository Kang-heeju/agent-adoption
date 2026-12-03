"""Paired before/after statistics where the unit is a page or a fact, not a trial.

Repeated trials of the same question are not independent draws: a page that hides
its price fails all thirty. Tests that count every trial as a pair overstate the
evidence, so these work on one difference per unit (a fact's or a page's change in
rate) and on resampling whole pages.
"""

import itertools
import math
import random
from collections.abc import Callable, Sequence

_MAX_EXACT = 20  # 2^20 sign patterns is about a second of pure Python


def holm_adjust(p_values: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values, in the order given."""
    order = sorted(range(len(p_values)), key=lambda index: p_values[index])
    adjusted = [0.0] * len(p_values)
    running = 0.0
    for rank, index in enumerate(order):
        running = max(running, min(1.0, p_values[index] * (len(p_values) - rank)))
        adjusted[index] = running
    return adjusted


def sign_flip_p(
    diffs: Sequence[float],
    *,
    max_exact: int = _MAX_EXACT,
    samples: int = 100_000,
    seed: int = 0,
) -> float:
    """Two-sided paired permutation test: could the differences' signs be chance?

    Under "no change" each unit's difference is as likely to be negative as
    positive. The p-value is the share of sign patterns whose total is at least as
    far from zero as the one observed. Zero differences carry no information and
    are dropped; with none left there is no evidence either way (1.0).
    Exact up to `max_exact` units, seeded random sampling beyond that.
    """
    sizes = [abs(diff) for diff in diffs if diff != 0]
    if not sizes:
        return 1.0
    observed = abs(sum(diff for diff in diffs if diff != 0))
    threshold = observed - 1e-12 * max(1.0, observed)
    if len(sizes) <= max_exact:
        patterns = itertools.product((1, -1), repeat=len(sizes))
        hits = sum(1 for signs in patterns if abs(_dot(signs, sizes)) >= threshold)
        return hits / float(2 ** len(sizes))
    rng = random.Random(seed)
    hits = sum(
        1
        for _ in range(samples)
        if abs(sum(size if rng.random() < 0.5 else -size for size in sizes)) >= threshold
    )
    return (hits + 1) / (samples + 1)


def _dot(signs: Sequence[int], sizes: Sequence[float]) -> float:
    return math.fsum(sign * size for sign, size in zip(signs, sizes, strict=True))


def signed_ranks(diffs: Sequence[float]) -> list[float]:
    """Ranks of the non-zero differences by size (ties share the mean rank), signed."""
    kept = [diff for diff in diffs if diff != 0]
    order = sorted(range(len(kept)), key=lambda index: abs(kept[index]))
    ranks = [0.0] * len(kept)
    start = 0
    while start < len(order):
        end = start
        while end + 1 < len(order) and math.isclose(
            abs(kept[order[end + 1]]), abs(kept[order[start]]), abs_tol=1e-12
        ):
            end += 1
        mean_rank = (start + end) / 2 + 1
        for position in range(start, end + 1):
            ranks[order[position]] = mean_rank
        start = end + 1
    return [math.copysign(rank, diff) for rank, diff in zip(ranks, kept, strict=True)]


def wilcoxon_signed_rank_p(diffs: Sequence[float]) -> float:
    """Two-sided exact Wilcoxon signed-rank test: the sign-flip test on ranks."""
    return sign_flip_p(signed_ranks(diffs))


def cluster_bootstrap_interval[T](
    clusters: Sequence[T],
    statistic: Callable[[list[T]], float],
    *,
    reps: int = 10_000,
    seed: int = 0,
    level: float = 0.95,
) -> tuple[float, float]:
    """Percentile interval of a statistic when whole clusters are resampled.

    Each cluster (a page with all of its facts and trials) is drawn with
    replacement, so the interval reflects how much the result depends on which
    pages happened to be in the set.
    """
    if not clusters:
        raise ValueError("군집이 하나도 없습니다.")
    rng = random.Random(seed)
    count = len(clusters)
    values = sorted(
        statistic([clusters[rng.randrange(count)] for _ in range(count)]) for _ in range(reps)
    )
    tail = (1 - level) / 2
    low = values[max(0, math.floor(tail * reps))]
    high = values[min(reps - 1, math.ceil((1 - tail) * reps) - 1)]
    return low, high


# 0.975 quantiles of Student's t by degrees of freedom (1-30), then the usual table steps
_T_975 = (
    12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
    2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
    2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042,
)  # fmt: skip
_T_975_LARGE = ((40, 2.021), (60, 2.000), (120, 1.980))
_Z_975 = 1.960


def t_critical_95(degrees: int) -> float:
    """Two-sided 95% critical value of Student's t (table; conservative between steps)."""
    if degrees < 1:
        raise ValueError("자유도는 1 이상이어야 합니다.")
    if degrees <= len(_T_975):
        return _T_975[degrees - 1]
    previous = _T_975[-1]
    for step, value in _T_975_LARGE:
        if degrees < step:
            return previous
        previous = value
    return previous if degrees < 1000 else _Z_975


def t_interval(diffs: Sequence[float]) -> tuple[float, float, float]:
    """Mean of one difference per unit and its 95% t interval: (mean, low, high)."""
    count = len(diffs)
    if count < 2:
        raise ValueError("단위가 둘 이상 있어야 구간을 구할 수 있습니다.")
    center = math.fsum(diffs) / count
    variance = math.fsum((diff - center) ** 2 for diff in diffs) / (count - 1)
    half = t_critical_95(count - 1) * math.sqrt(variance / count)
    return center, center - half, center + half


def binary_icc(successes: Sequence[int], trials: int) -> float | None:
    """ICC(1,1) of right/wrong trials grouped by unit; None when nothing varies.

    Near 1: a unit's trials all agree, so repeating a trial adds almost no
    information. One trial is then worth 1 / (1 + (trials - 1) * ICC) independent ones.
    """
    if trials < 2 or len(successes) < 2:
        return None
    rates = [count / trials for count in successes]
    grand = math.fsum(rates) / len(rates)
    between = trials * math.fsum((rate - grand) ** 2 for rate in rates) / (len(rates) - 1)
    within = math.fsum(rate * (1 - rate) for rate in rates) * trials / (trials - 1) / len(rates)
    if between + (trials - 1) * within == 0:
        return None
    return (between - within) / (between + (trials - 1) * within)
