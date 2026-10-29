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
