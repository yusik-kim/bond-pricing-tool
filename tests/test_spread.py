from datetime import date

import pytest

from bondpricer.bond import Bond
from bondpricer.curve import DiscountCurve
from bondpricer.spread import price_with_spread, z_spread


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
    return DiscountCurve([1, 2, 3, 4, 5], [0.030, 0.032, 0.034, 0.035, 0.036])


def test_z_spread_recovers_zero_against_fair_value(bond, curve):
    valuation_date = bond.issue_date
    fair_value = bond.fair_value(curve, valuation_date)
    z = z_spread(bond, fair_value, curve, valuation_date)
    assert z == pytest.approx(0.0, abs=1e-8)


def test_z_spread_reprices_perturbed_market_price(bond, curve):
    valuation_date = bond.issue_date
    fair_value = bond.fair_value(curve, valuation_date)
    market_price = fair_value - 1.50  # bond trades cheap to the curve
    z = z_spread(bond, market_price, curve, valuation_date)
    assert z > 0  # cheap bond -> positive spread
    reprice = price_with_spread(bond, curve, z, valuation_date)
    assert reprice == pytest.approx(market_price, abs=1e-6)


def test_rich_bond_gives_negative_spread(bond, curve):
    valuation_date = bond.issue_date
    fair_value = bond.fair_value(curve, valuation_date)
    market_price = fair_value + 1.50  # bond trades rich to the curve
    z = z_spread(bond, market_price, curve, valuation_date)
    assert z < 0
