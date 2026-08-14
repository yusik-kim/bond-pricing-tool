import pytest

from bondpricer.bootstrap import Deposit, Swap, bootstrap_curve, par_swap_rate


DEPOSITS = [Deposit(tenor=0.5, rate=0.0350), Deposit(tenor=1.0, rate=0.0360)]
SWAPS = [
    Swap(tenor=2.0, fixed_rate=0.0380, frequency=1),
    Swap(tenor=3.0, fixed_rate=0.0385, frequency=1),
    Swap(tenor=4.0, fixed_rate=0.0390, frequency=1),
    Swap(tenor=5.0, fixed_rate=0.0395, frequency=1),
]


def test_deposit_discount_factors_match_simple_rate_formula():
    curve = bootstrap_curve(DEPOSITS, SWAPS)
    for dep in DEPOSITS:
        expected_df = 1.0 / (1.0 + dep.rate * dep.tenor)
        assert curve.discount_factor(dep.tenor) == pytest.approx(expected_df, rel=1e-9)


def test_bootstrapped_curve_reprices_input_swap_rates():
    curve = bootstrap_curve(DEPOSITS, SWAPS)
    for swp in SWAPS:
        implied_rate = par_swap_rate(curve, swp.tenor, swp.frequency)
        assert implied_rate == pytest.approx(swp.fixed_rate, abs=1e-8)


def test_curve_pillars_sorted_regardless_of_input_order():
    shuffled_swaps = list(reversed(SWAPS))
    curve = bootstrap_curve(DEPOSITS, shuffled_swaps)
    assert list(curve.times) == sorted(curve.times)


def test_rejects_non_integer_period_count():
    with pytest.raises(ValueError):
        bootstrap_curve([], [Swap(tenor=2.5, fixed_rate=0.04, frequency=1)])
