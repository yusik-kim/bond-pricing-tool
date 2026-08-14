"""Independent cross-check against QuantLib-Python.

Nothing else in this package imports QuantLib -- it's a large, optional
dependency (see requirements-dev.txt) needed only to verify the from-scratch
engine, never to run it. This module is the one place that bridges our
DiscountCurve/Bond objects into QuantLib's equivalents, so the two can be
asked to price the exact same thing and compared.

Two choices here matter for the comparison to be meaningful (a tight match,
not just "roughly similar"):
- `ql.DiscountCurve` (not `ql.ZeroCurve`) is used because it interpolates
  log-linearly on the discount factors themselves -- mathematically the same
  thing as curve.py's "linear interpolation of ln(DF)". Using ZeroCurve
  instead would interpolate the *rates* linearly, a different curve shape
  between pillars, and the two engines would disagree even with identical
  inputs.
- `ql.ActualActual(ql.ActualActual.ISMA, schedule)` matches bond.py's
  ACT/ACT_ICMA day count for coupon accrual exactly (QuantLib's enum kept
  the convention's older name, ISMA, but it's the same rule as ICMA).
"""
from datetime import date

import QuantLib as ql

from .bond import Bond
from .curve import DiscountCurve

_FREQUENCY_MAP = {
    1: ql.Annual,
    2: ql.Semiannual,
    4: ql.Quarterly,
    12: ql.Monthly,
}


def _to_ql_date(d: date) -> ql.Date:
    return ql.Date(d.day, d.month, d.year)


def build_quantlib_curve(curve: DiscountCurve, valuation_date: date) -> ql.YieldTermStructureHandle:
    """Re-express our DiscountCurve as a QuantLib DiscountCurve anchored at
    `valuation_date`, using the SAME discount factors our own curve would
    report at each pillar (so any difference in downstream bond prices can
    only come from how the two libraries handle bond cash flows, not from
    disagreeing about the curve itself)."""
    ql_date = _to_ql_date(valuation_date)

    # QuantLib wants actual dates, not "years from now" -- convert each
    # pillar time back into a date the same way bond.py turns a date into a
    # time (ACT/365F), so the round trip is consistent.
    dates = [ql_date]
    discount_factors = [1.0]
    for t in curve.times:
        days = round(t * 365)
        pillar_date = valuation_date.toordinal() + days
        dates.append(_to_ql_date(date.fromordinal(pillar_date)))
        discount_factors.append(curve.discount_factor(t))

    term_structure = ql.DiscountCurve(dates, discount_factors, ql.Actual365Fixed())
    term_structure.enableExtrapolation()
    return ql.YieldTermStructureHandle(term_structure)


def build_quantlib_bond(bond: Bond) -> ql.FixedRateBond:
    """Rebuild `bond` as a ql.FixedRateBond with a schedule generated the
    same way bond.py does: backward from maturity, no calendar/holiday
    adjustment (ql.NullCalendar(), ql.Unadjusted) since bond.py doesn't do
    holiday adjustment either."""
    if bond.frequency not in _FREQUENCY_MAP:
        raise ValueError(f"Unsupported frequency for QuantLib comparison: {bond.frequency}")

    schedule = ql.Schedule(
        _to_ql_date(bond.issue_date),
        _to_ql_date(bond.maturity_date),
        ql.Period(_FREQUENCY_MAP[bond.frequency]),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        False,
    )
    # QuantLib's enum is still named ISMA (ICMA's predecessor name) even
    # though the convention itself is the one now called ACT/ACT ICMA.
    daycount = ql.ActualActual(ql.ActualActual.ISMA, schedule)

    return ql.FixedRateBond(
        0,  # settlementDays: 0, to match bond.py's fair_value() having no settlement lag
        bond.face,
        schedule,
        [bond.coupon_rate],
        daycount,
    )


def quantlib_fair_value(bond: Bond, curve: DiscountCurve, valuation_date: date) -> float:
    """The QuantLib-computed equivalent of bond.fair_value(curve,
    valuation_date). Note: this mutates QuantLib's global evaluation date
    (a QuantLib design quirk, not ours) -- fine for a one-off comparison
    script or test, but not something to call from inside a tight loop
    with different valuation dates without being aware of it."""
    ql.Settings.instance().evaluationDate = _to_ql_date(valuation_date)
    curve_handle = build_quantlib_curve(curve, valuation_date)
    ql_bond = build_quantlib_bond(bond)
    ql_bond.setPricingEngine(ql.DiscountingBondEngine(curve_handle))
    return ql_bond.NPV()
