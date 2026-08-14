import math
from datetime import date

import pytest

from bondpricer.bond import Bond
from bondpricer.curve import DiscountCurve
from bondpricer.daycount import act365f
from bondpricer.risk import convexity, dv01, modified_duration


@pytest.fixture
def bond():
    return Bond(
        face=100.0,
        coupon_rate=0.04,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2029, 1, 15),
        frequency=1,
    )


@pytest.fixture
def curve():
    return DiscountCurve.flat(0.03)


def _analytic_duration_and_convexity(bond, curve, valuation_date):
    """Closed form for continuous compounding: D_mod = D_mac = sum(t*PV)/P,
    convexity = sum(t^2*PV)/P."""
    price = bond.fair_value(curve, valuation_date)
    weighted_t = 0.0
    weighted_t2 = 0.0
    for cf_date, amount in bond.cash_flows():
        if cf_date <= valuation_date:
            continue
        t = act365f(valuation_date, cf_date)
        pv = amount * curve.discount_factor(t)
        weighted_t += t * pv
        weighted_t2 += t * t * pv
    return weighted_t / price, weighted_t2 / price


def test_dv01_is_positive_for_long_bond(bond, curve):
    assert dv01(bond, curve, valuation_date=bond.issue_date) > 0


def test_dv01_matches_finite_difference_definition(bond, curve):
    valuation_date = bond.issue_date
    base = bond.fair_value(curve, valuation_date)
    bumped = bond.fair_value(curve.bump(1e-4), valuation_date)
    expected = -(bumped - base)
    assert dv01(bond, curve, valuation_date) == pytest.approx(expected, rel=1e-9)


def test_modified_duration_matches_closed_form(bond, curve):
    valuation_date = bond.issue_date
    expected_dur, _ = _analytic_duration_and_convexity(bond, curve, valuation_date)
    computed = modified_duration(bond, curve, valuation_date)
    assert computed == pytest.approx(expected_dur, rel=1e-6)


def test_convexity_matches_closed_form(bond, curve):
    valuation_date = bond.issue_date
    _, expected_conv = _analytic_duration_and_convexity(bond, curve, valuation_date)
    computed = convexity(bond, curve, valuation_date)
    assert computed == pytest.approx(expected_conv, rel=1e-4)


def test_longer_maturity_has_higher_duration(curve):
    short_bond = Bond(100.0, 0.04, date(2024, 1, 15), date(2027, 1, 15), 1)
    long_bond = Bond(100.0, 0.04, date(2024, 1, 15), date(2034, 1, 15), 1)
    d_short = modified_duration(short_bond, curve, valuation_date=date(2024, 1, 15))
    d_long = modified_duration(long_bond, curve, valuation_date=date(2024, 1, 15))
    assert d_long > d_short
