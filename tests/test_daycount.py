from datetime import date

import pytest

from bondpricer.daycount import act360, act365f, thirty360, act_act_icma, year_fraction


def test_act360():
    assert act360(date(2024, 1, 1), date(2024, 7, 1)) == pytest.approx(182 / 360)


def test_act365f():
    assert act365f(date(2024, 1, 1), date(2025, 1, 1)) == pytest.approx(366 / 365)


def test_thirty360():
    assert thirty360(date(2024, 1, 30), date(2024, 3, 30)) == pytest.approx(60 / 360)
    assert thirty360(date(2024, 1, 31), date(2024, 2, 28)) == pytest.approx(28 / 360)


def test_act_act_icma_full_period_equals_inverse_frequency():
    # A full, regular coupon period must accrue exactly 1/frequency.
    p_start, p_end = date(2024, 1, 15), date(2024, 7, 15)
    frac = act_act_icma(p_start, p_end, p_start, p_end, frequency=2)
    assert frac == pytest.approx(0.5)


def test_act_act_icma_partial_period():
    p_start, p_end = date(2024, 1, 15), date(2024, 7, 15)
    mid = date(2024, 4, 15)  # 91 days into a 182-day period
    frac = act_act_icma(p_start, mid, p_start, p_end, frequency=2)
    expected = (mid - p_start).days / (2 * (p_end - p_start).days)
    assert frac == pytest.approx(expected)


def test_year_fraction_dispatch_unknown_convention():
    with pytest.raises(ValueError):
        year_fraction(date(2024, 1, 1), date(2024, 2, 1), "NOT_A_CONVENTION")
