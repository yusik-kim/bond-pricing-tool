"""Fixed-rate bullet bond: coupon schedule, cash flows, fair value.

"Bullet" just means the whole face value is repaid in one lump sum at
maturity (as opposed to amortizing bonds that pay principal back
gradually). This is the plain-vanilla case: a fixed coupon rate, paid on
a regular schedule (e.g. every 6 months), plus the face value back at
the end.
"""
import calendar
from dataclasses import dataclass, field
from datetime import date

from .daycount import act365f, year_fraction


def _add_months(d: date, months: int) -> date:
    """Add (or subtract, if negative) whole calendar months to a date,
    clamping the day if the target month is shorter (e.g. Jan 31 - 1
    month becomes Dec 31, not an invalid "Dec 31.x"). Used to walk
    backward from the maturity date in fixed steps to build the coupon
    schedule."""
    month_index = d.month - 1 + months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


@dataclass
class Bond:
    face: float          # principal / redemption amount, e.g. 100
    coupon_rate: float   # annual coupon rate, e.g. 0.04 for 4%
    issue_date: date
    maturity_date: date
    frequency: int  # coupons per year: 1 = annual, 2 = semiannual
    daycount: str = "ACT/ACT_ICMA"
    _schedule: list = field(init=False, repr=False)

    def __post_init__(self):
        if self.maturity_date <= self.issue_date:
            raise ValueError("maturity_date must be after issue_date")
        if 12 % self.frequency != 0:
            raise ValueError("frequency must divide 12 (1, 2, 4, 12, ...)")
        self._schedule = self._generate_schedule()

    def _generate_schedule(self) -> list:
        """Unadjusted coupon dates, generated backward from maturity to
        issue. Working backward from maturity (rather than forward from
        issue) is standard market practice: it guarantees the LAST coupon
        date always lands exactly on the maturity date, and pushes any
        odd/irregular ("stub") period to the front of the bond's life
        instead of the back."""
        step_months = 12 // self.frequency
        dates = [self.maturity_date]
        current = self.maturity_date
        while True:
            prev = _add_months(current, -step_months)
            if prev <= self.issue_date:
                break
            dates.append(prev)
            current = prev
        dates.append(self.issue_date)
        dates.reverse()
        return dates

    def cash_flows(self) -> list:
        """List of (date, amount) tuples: one entry per coupon payment,
        plus the face value added onto the very last payment. This is
        just the schedule of "what gets paid, and when" -- nothing is
        discounted to present value here yet, that happens in
        fair_value() below."""
        sched = self._schedule
        flows = []
        for i in range(1, len(sched)):
            period_start, period_end = sched[i - 1], sched[i]
            # How big is this coupon? coupon_rate is an ANNUAL rate, so
            # we scale it down by the fraction of a year this particular
            # period actually covers (usually ~1/frequency exactly, via
            # ACT/ACT_ICMA -- see daycount.py).
            accrual = year_fraction(
                period_start,
                period_end,
                self.daycount,
                period_start=period_start,
                period_end=period_end,
                frequency=self.frequency,
            )
            coupon = self.face * self.coupon_rate * accrual
            amount = coupon + (self.face if i == len(sched) - 1 else 0.0)
            flows.append((period_end, amount))
        return flows

    def fair_value(self, curve, valuation_date: date = None) -> float:
        """The core pricing formula: FV = sum_i C_i * DF(t_i).

        For each future cash flow C_i (coupon, or coupon+face at the
        end), look up how much a dollar landing on that date is worth
        today (its discount factor from `curve`), multiply, and add up
        all the results. Cash flows that have already been paid (on or
        before `valuation_date`) are skipped -- once a coupon is paid,
        it's no longer part of what a buyer today would be paying for.

        `t_i` -- "how many years from now is this cash flow" -- always
        uses ACT/365F (see daycount.py), independent of whatever
        day-count convention was used to size the coupon itself.
        """
        valuation_date = valuation_date or self.issue_date
        pv = 0.0
        for cf_date, amount in self.cash_flows():
            if cf_date <= valuation_date:
                continue
            t = act365f(valuation_date, cf_date)
            pv += amount * curve.discount_factor(t)
        return pv
