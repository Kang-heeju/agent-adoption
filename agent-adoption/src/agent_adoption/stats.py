"""Small statistics for rates over repeated agent runs."""

import math

_Z_95 = 1.959963984540054


def wilson_interval(successes: int, trials: int) -> tuple[float, float] | None:
    """95% Wilson score interval of a proportion; None without trials.

    Better than the normal approximation at the small counts and extreme rates
    (0/30, 30/30) that adoption runs produce.
    """
    if trials <= 0:
        return None
    if not 0 <= successes <= trials:
        raise ValueError(f"성공 수({successes})가 0과 시행 수({trials}) 사이가 아닙니다.")
    rate = successes / trials
    z2 = _Z_95**2
    center = (rate + z2 / (2 * trials)) / (1 + z2 / trials)
    half = _Z_95 * math.sqrt(rate * (1 - rate) / trials + z2 / (4 * trials**2)) / (1 + z2 / trials)
    return max(0.0, center - half), min(1.0, center + half)


def mcnemar_exact(improved: int, worsened: int) -> float:
    """Two-sided exact McNemar p-value from the discordant pairs of a paired test.

    Only flips carry information: items right both times or wrong both times say
    nothing about the change. With no flips there is no evidence either way (1.0).
    """
    if improved < 0 or worsened < 0:
        raise ValueError("뒤바뀐 쌍의 수는 0 이상이어야 합니다.")
    flips = improved + worsened
    if flips == 0:
        return 1.0
    tail = sum(math.comb(flips, k) for k in range(min(improved, worsened) + 1)) / 2**flips
    return min(1.0, 2.0 * float(tail))
