"""Day-count fraction conventions.

A "day-count fraction" answers one question: given two dates, what fraction
of a year is that? The answer depends on the convention, because different
markets count days differently (some pretend every month has 30 days, some
count actual calendar days, some divide by 360 instead of 365...). Getting
the convention wrong is one of the most common sources of a pricing bug
that's off by a tiny, confusing amount.

Two distinct roles in this codebase:
- Coupon accrual (how big a cash flow is): uses the bond's own convention,
  e.g. ACT/ACT ICMA for government bonds.
- Curve time (where a cash flow sits on the discount curve's time axis):
  uses ACT/365F (`act365f`), called directly by bond.py.
"""
from datetime import date


def act360(d1: date, d2: date) -> float:
    """Actual calendar days between d1 and d2, divided by 360.

    Common for money-market instruments like deposits. The "360" is a
    historical convention, not a mistake -- it makes mental arithmetic
    easier (30-day "months") even though real months vary in length.
    """
    return (d2 - d1).days / 360.0


def act365f(d1: date, d2: date) -> float:
    """Actual calendar days between d1 and d2, divided by 365 (fixed,
    even in a leap year -- that's what the "F" means). This is the
    convention used everywhere in this codebase to convert a calendar
    date into "t", the plain number of years used as the input to
    DiscountCurve.discount_factor(t).
    """
    return (d2 - d1).days / 365.0


def thirty360(d1: date, d2: date) -> float:
    """30/360 US (bond basis): pretend every month has exactly 30 days,
    then count "months" and divide by 360. Simpler than actual calendar
    counting, and still common for corporate bonds and some swaps.
    """
    d1_day = min(d1.day, 30)
    d2_day = min(d2.day, 30) if d1_day == 30 else d2.day
    return ((d2.year - d1.year) * 360 + (d2.month - d1.month) * 30 + (d2_day - d1_day)) / 360.0


def act_act_icma(d1: date, d2: date, period_start: date, period_end: date, frequency: int) -> float:
    """ICMA actual/actual: the government-bond market standard.

    Instead of a fixed 360 or 365, the year is defined by the bond's own
    coupon period: a full coupon period is worth exactly 1/frequency of a
    year (so a semiannual bond's period is exactly 0.5, no matter how many
    calendar days it actually spans). A partial period (d1 to d2 inside a
    longer period_start/period_end window) gets the matching fraction of
    that 1/frequency.
    """
    period_days = (period_end - period_start).days
    return (d2 - d1).days / (frequency * period_days)


_CONVENTIONS = {
    "ACT/360": lambda d1, d2, **kw: act360(d1, d2),
    "ACT/365F": lambda d1, d2, **kw: act365f(d1, d2),
    "30/360": lambda d1, d2, **kw: thirty360(d1, d2),
    "ACT/ACT_ICMA": lambda d1, d2, period_start, period_end, frequency, **kw: act_act_icma(
        d1, d2, period_start, period_end, frequency
    ),
}


def year_fraction(d1: date, d2: date, convention: str, **kwargs) -> float:
    """Look up the right formula by name and run it. Having one entry
    point means the rest of the codebase never needs an if/elif chain
    to pick a day-count rule -- it just passes the convention string
    through.
    """
    try:
        fn = _CONVENTIONS[convention]
    except KeyError:
        raise ValueError(f"Unknown day-count convention: {convention!r}")
    return fn(d1, d2, **kwargs)
