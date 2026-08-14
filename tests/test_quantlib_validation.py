"""Cross-check our pricing engine against QuantLib-Python.

Deliberately offline: the curve below is a fixed snapshot, not a live
fetch, so this test's result never depends on network access or today's
market data (see examples/validate_live.py for the live version). It
still gives real assurance -- if bond.py or curve.py ever drift from
correct discounting math, this is the test that would catch it, because
QuantLib is an independent implementation of the same finance, not a
copy of ours.

Skips cleanly if QuantLib isn't installed (it's a dev-only dependency,
see requirements-dev.txt), so the rest of the suite is unaffected.
"""
from datetime import date

import pytest

pytest.importorskip("QuantLib")

from bondpricer.bond import Bond
from bondpricer.curve import DiscountCurve
from bondpricer.quantlib_compare import quantlib_fair_value

# A representative snapshot curve (not live data) with the shape of a
# normal, upward-sloping curve -- shorter rates lower than longer ones.
SNAPSHOT_CURVE = DiscountCurve(
    times=[0.25, 0.5, 1, 2, 3, 5, 7, 10],
    zero_rates=[0.0238, 0.0248, 0.0261, 0.0270, 0.0274, 0.0283, 0.0296, 0.0317],
)

VALUATION_DATE = date(2026, 8, 13)


def test_fair_value_matches_quantlib_for_semiannual_bond():
    bond = Bond(
        face=100.0,
        coupon_rate=0.04,
        issue_date=VALUATION_DATE,
        maturity_date=date(2031, 8, 13),
        frequency=2,
    )
    ours = bond.fair_value(SNAPSHOT_CURVE, VALUATION_DATE)
    theirs = quantlib_fair_value(bond, SNAPSHOT_CURVE, VALUATION_DATE)
    assert ours == pytest.approx(theirs, rel=1e-5)


def test_fair_value_matches_quantlib_for_annual_bond():
    bond = Bond(
        face=100.0,
        coupon_rate=0.025,
        issue_date=VALUATION_DATE,
        maturity_date=date(2033, 8, 13),
        frequency=1,
    )
    ours = bond.fair_value(SNAPSHOT_CURVE, VALUATION_DATE)
    theirs = quantlib_fair_value(bond, SNAPSHOT_CURVE, VALUATION_DATE)
    assert ours == pytest.approx(theirs, rel=1e-5)


def test_fair_value_matches_quantlib_short_maturity_within_first_pillar():
    # Single regular monthly period, maturing ~1 month out -- exercises the
    # near-t=0 interpolation branch in curve.py (t <= times[0] = 0.25), while
    # staying a fully regular period (no stub) so the comparison still
    # isolates curve/pricing correctness rather than stub-period handling.
    bond = Bond(
        face=100.0,
        coupon_rate=0.03,
        issue_date=VALUATION_DATE,
        maturity_date=date(2026, 9, 13),
        frequency=12,
    )
    ours = bond.fair_value(SNAPSHOT_CURVE, VALUATION_DATE)
    theirs = quantlib_fair_value(bond, SNAPSHOT_CURVE, VALUATION_DATE)
    assert ours == pytest.approx(theirs, rel=1e-5)
