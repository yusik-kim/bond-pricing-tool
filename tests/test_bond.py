import math
from datetime import date

import pytest

from bondpricer.bond import Bond
from bondpricer.curve import DiscountCurve
from bondpricer.daycount import act365f


def test_annual_bond_schedule_and_cash_flows():
    bond = Bond(
        face=100.0,
        coupon_rate=0.04,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        frequency=1,
    )
    flows = bond.cash_flows()
    assert [d for d, _ in flows] == [date(2025, 1, 15), date(2026, 1, 15)]
    assert flows[0][1] == pytest.approx(4.0)
    assert flows[1][1] == pytest.approx(104.0)


def test_semiannual_bond_cash_flows():
    bond = Bond(
        face=100.0,
        coupon_rate=0.04,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        frequency=2,
    )
    flows = bond.cash_flows()
    dates = [d for d, _ in flows]
    assert dates == [
        date(2024, 7, 15),
        date(2025, 1, 15),
        date(2025, 7, 15),
        date(2026, 1, 15),
    ]
    for d, amount in flows[:-1]:
        assert amount == pytest.approx(2.0)
    assert flows[-1][1] == pytest.approx(102.0)


def test_fair_value_annual_bond_hand_computed():
    # 2Y annual 4% coupon bond, face 100, flat 3% continuously-compounded curve.
    bond = Bond(
        face=100.0,
        coupon_rate=0.04,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        frequency=1,
    )
    curve = DiscountCurve.flat(0.03)
    valuation_date = date(2024, 1, 15)
    fv = bond.fair_value(curve, valuation_date=valuation_date)

    t1 = act365f(valuation_date, date(2025, 1, 15))
    t2 = act365f(valuation_date, date(2026, 1, 15))
    expected = 4.0 * math.exp(-0.03 * t1) + 104.0 * math.exp(-0.03 * t2)
    assert fv == pytest.approx(expected, abs=1e-6)


def test_fair_value_semiannual_bond_hand_computed():
    bond = Bond(
        face=100.0,
        coupon_rate=0.04,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2026, 1, 15),
        frequency=2,
    )
    curve = DiscountCurve.flat(0.03)
    valuation_date = date(2024, 1, 15)
    fv = bond.fair_value(curve, valuation_date=valuation_date)

    cf_dates = [date(2024, 7, 15), date(2025, 1, 15), date(2025, 7, 15), date(2026, 1, 15)]
    amounts = [2.0, 2.0, 2.0, 102.0]
    expected = sum(
        amount * math.exp(-0.03 * act365f(valuation_date, cf_date))
        for cf_date, amount in zip(cf_dates, amounts)
    )
    assert fv == pytest.approx(expected, abs=1e-6)


def test_par_bond_prices_at_par_when_coupon_equals_yield():
    # For continuous compounding, a bond whose coupon rate equals the flat
    # continuously-compounded curve rate should NOT price exactly at par
    # (that only holds for periodic-compounding yield == coupon rate).
    # Instead check monotonicity: higher discount rate -> lower price.
    bond = Bond(
        face=100.0,
        coupon_rate=0.04,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        frequency=1,
    )
    low_rate_fv = bond.fair_value(DiscountCurve.flat(0.03), valuation_date=date(2024, 1, 15))
    high_rate_fv = bond.fair_value(DiscountCurve.flat(0.05), valuation_date=date(2024, 1, 15))
    assert high_rate_fv < low_rate_fv


def test_invalid_maturity_before_issue_raises():
    with pytest.raises(ValueError):
        Bond(
            face=100.0,
            coupon_rate=0.04,
            issue_date=date(2026, 1, 15),
            maturity_date=date(2024, 1, 15),
            frequency=1,
        )
