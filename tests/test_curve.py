import math

import pytest

from bondpricer.curve import DiscountCurve


def test_flat_curve_discount_factor():
    curve = DiscountCurve.flat(0.03)
    assert curve.discount_factor(1.0) == pytest.approx(math.exp(-0.03 * 1.0))
    assert curve.discount_factor(5.0) == pytest.approx(math.exp(-0.03 * 5.0))


def test_flat_curve_zero_rate_round_trips():
    curve = DiscountCurve.flat(0.0275)
    assert curve.zero_rate(3.0) == pytest.approx(0.0275)


def test_flat_curve_forward_rate_equals_zero_rate():
    curve = DiscountCurve.flat(0.04)
    assert curve.forward_rate(1.0, 2.0) == pytest.approx(0.04)


def test_discount_factor_at_zero_is_one():
    curve = DiscountCurve.flat(0.03)
    assert curve.discount_factor(0.0) == 1.0


def test_log_linear_interpolation_between_pillars():
    times = [1.0, 2.0]
    rates = [0.02, 0.03]
    curve = DiscountCurve(times, rates)
    # ln(DF) should be linear in t between pillars.
    log_df_1 = -0.02 * 1.0
    log_df_2 = -0.03 * 2.0
    t = 1.5
    expected_log_df = log_df_1 + (t - 1.0) / (2.0 - 1.0) * (log_df_2 - log_df_1)
    assert curve.discount_factor(t) == pytest.approx(math.exp(expected_log_df))


def test_extrapolation_beyond_last_pillar_uses_flat_zero_rate():
    curve = DiscountCurve([1.0, 2.0], [0.02, 0.03])
    assert curve.zero_rate(10.0) == pytest.approx(0.03)


def test_bump_shifts_zero_rates_in_parallel():
    curve = DiscountCurve([1.0, 5.0], [0.02, 0.03])
    bumped = curve.bump(0.0001)
    assert bumped.zero_rate(1.0) == pytest.approx(curve.zero_rate(1.0) + 0.0001)
    assert bumped.zero_rate(5.0) == pytest.approx(curve.zero_rate(5.0) + 0.0001)


def test_rejects_non_increasing_times():
    with pytest.raises(ValueError):
        DiscountCurve([2.0, 1.0], [0.02, 0.03])
