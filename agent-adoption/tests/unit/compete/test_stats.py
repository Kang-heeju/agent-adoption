import pytest

from agent_adoption.stats import wilson_interval


def test_wilson_interval_matches_known_values() -> None:
    low, high = wilson_interval(15, 30) or (0, 0)
    assert low == pytest.approx(0.3315, abs=1e-3)
    assert high == pytest.approx(0.6685, abs=1e-3)


def test_wilson_interval_stays_inside_zero_and_one_at_the_edges() -> None:
    low, high = wilson_interval(0, 30) or (1, 1)
    assert low == 0.0 and 0.0 < high < 0.15
    low, high = wilson_interval(30, 30) or (0, 0)
    assert 0.85 < low < 1.0 and high == pytest.approx(1.0)


def test_wilson_interval_without_trials_or_with_bad_counts() -> None:
    assert wilson_interval(0, 0) is None
    with pytest.raises(ValueError):
        wilson_interval(5, 3)


def test_mcnemar_exact_matches_the_binomial_test() -> None:
    from agent_adoption.stats import mcnemar_exact

    assert mcnemar_exact(0, 0) == 1.0
    assert mcnemar_exact(6, 0) == pytest.approx(2 / 2**6)  # 0.03125
    assert mcnemar_exact(10, 2) == pytest.approx(0.03857, abs=1e-4)
    assert mcnemar_exact(3, 3) == 1.0
    with pytest.raises(ValueError):
        mcnemar_exact(-1, 2)
