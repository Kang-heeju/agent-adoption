"""Paired statistics that treat the page (or the fact) as the unit, not the trial."""

import pytest

from agent_adoption.paired_stats import (
    cluster_bootstrap_interval,
    holm_adjust,
    sign_flip_p,
    signed_ranks,
    wilcoxon_signed_rank_p,
)


def test_holm_multiplies_by_remaining_tests_and_keeps_order() -> None:
    assert holm_adjust([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_holm_caps_at_one_and_handles_no_tests() -> None:
    assert holm_adjust([0.5, 0.9]) == pytest.approx([1.0, 1.0])
    assert holm_adjust([]) == []


def test_sign_flip_with_every_difference_positive_is_two_over_two_to_the_n() -> None:
    assert sign_flip_p([0.1, 0.2, 0.3, 0.4, 0.5]) == pytest.approx(2 / 2**5)


def test_sign_flip_ignores_zero_differences_and_has_no_evidence_without_any() -> None:
    assert sign_flip_p([0.0, 0.0]) == 1.0
    assert sign_flip_p([0.0, 0.3, 0.3, 0.0]) == pytest.approx(2 / 2**2)


def test_sign_flip_is_symmetric_and_balanced_differences_give_one() -> None:
    assert sign_flip_p([1.0, -1.0]) == 1.0
    assert sign_flip_p([-0.1, -0.2, -0.3]) == sign_flip_p([0.1, 0.2, 0.3])


def test_sign_flip_falls_back_to_seeded_sampling_for_many_differences() -> None:
    diffs = [0.1] * 30
    first = sign_flip_p(diffs, max_exact=10, samples=2000, seed=7)
    assert first == sign_flip_p(diffs, max_exact=10, samples=2000, seed=7)
    assert first < 0.01


def test_signed_ranks_average_ties_and_drop_zeros() -> None:
    assert signed_ranks([0.3, -0.1, 0.0, 0.1]) == [3.0, -1.5, 1.5]


def test_wilcoxon_matches_the_textbook_value() -> None:
    # n=6, one negative difference with the smallest rank: W- = 1, exact two-sided p = 4/64
    assert wilcoxon_signed_rank_p([5, 4, 3, 2, 6, -1]) == pytest.approx(4 / 64)


def test_bootstrap_interval_of_identical_clusters_is_a_point() -> None:
    low, high = cluster_bootstrap_interval(
        [0.2, 0.2, 0.2], lambda sample: sum(sample) / len(sample)
    )
    assert (low, high) == pytest.approx((0.2, 0.2))


def test_bootstrap_interval_is_seeded_and_brackets_the_mean() -> None:
    values = [0.0, 0.1, 0.2, 0.5, 0.9, 1.0, 0.3, 0.4]

    def mean(sample: list[float]) -> float:
        return sum(sample) / len(sample)

    first = cluster_bootstrap_interval(values, mean, reps=2000, seed=3)
    assert first == cluster_bootstrap_interval(values, mean, reps=2000, seed=3)
    assert first[0] < mean(values) < first[1]


def test_bootstrap_interval_needs_clusters() -> None:
    with pytest.raises(ValueError):
        cluster_bootstrap_interval([], lambda sample: 0.0)


def test_t_interval_uses_the_t_quantile_for_few_units() -> None:
    from agent_adoption.paired_stats import t_interval

    mean, low, high = t_interval([0.1, 0.3, 0.2, 0.4])
    # sd = 0.1291, se = 0.06455, t(3) = 3.182
    assert mean == pytest.approx(0.25)
    assert (low, high) == pytest.approx((0.25 - 3.182 * 0.06455, 0.25 + 3.182 * 0.06455), abs=1e-3)


def test_t_interval_needs_two_units() -> None:
    from agent_adoption.paired_stats import t_interval

    with pytest.raises(ValueError):
        t_interval([0.1])


def test_icc_is_one_when_every_unit_is_all_or_nothing() -> None:
    from agent_adoption.paired_stats import binary_icc

    assert binary_icc([0, 30, 30, 0], 30) == pytest.approx(1.0)


def test_icc_is_near_zero_when_units_do_not_differ() -> None:
    from agent_adoption.paired_stats import binary_icc

    assert binary_icc([15, 15, 15, 15], 30) == pytest.approx(-1 / 29)


def test_icc_is_undefined_without_any_variation() -> None:
    from agent_adoption.paired_stats import binary_icc

    assert binary_icc([30, 30, 30], 30) is None
