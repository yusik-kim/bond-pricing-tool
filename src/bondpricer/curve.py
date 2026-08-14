"""The discount curve: the single most important object in this codebase.

A discount curve answers one question for any point in time t (in years
from today): "how much is $1 received at time t worth today?" That answer
is called the discount factor, DF(t). Every price this tool computes is
just: take each future cash flow, multiply by DF(that cash flow's time),
and add up the results.

We only ever have DF at a handful of known times -- the "pillars" (e.g.
0.5y, 1y, 2y, 5y), each backed by a real market quote. Everything in
between has to be interpolated, and everything beyond the last pillar has
to be extrapolated. This class does both, using continuous compounding
throughout: DF(t) = e^(-r*t), where r is the "zero rate" for maturity t.
"""
import numpy as np


class DiscountCurve:
    def __init__(self, times, zero_rates):
        times = np.asarray(times, dtype=float)
        zero_rates = np.asarray(zero_rates, dtype=float)
        if len(times) == 0:
            raise ValueError("DiscountCurve needs at least one pillar")
        if np.any(times <= 0):
            raise ValueError("pillar times must be > 0")
        if np.any(np.diff(times) <= 0):
            raise ValueError("pillar times must be strictly increasing")
        self.times = times
        self.zero_rates = zero_rates
        # ln(DF) at each pillar. Since DF(t) = e^(-r*t), this is simply
        # -r*t -- a straight line through the origin. We interpolate in
        # THIS space (not in raw DF, and not in raw rate) because a
        # straight line here is exactly what continuous compounding
        # predicts between two known points, and it avoids the little
        # kinks in the implied forward rate that plain linear-on-DF or
        # linear-on-rate interpolation would create. This technique is
        # called "log-linear interpolation".
        self._log_df = -zero_rates * times

    @classmethod
    def from_discount_factors(cls, times, discount_factors):
        """Alternative constructor: if you already have discount factors
        (e.g. from bootstrapping) rather than rates, convert them to zero
        rates first (r = -ln(DF)/t) since that's what __init__ stores."""
        times = np.asarray(times, dtype=float)
        dfs = np.asarray(discount_factors, dtype=float)
        return cls(times, -np.log(dfs) / times)

    @classmethod
    def flat(cls, rate, far_pillar=100.0):
        """A curve with the same zero rate at every maturity. Handy for
        simple examples and tests -- a single far-out pillar is enough
        because the interpolation/extrapolation logic below is exact for
        a flat rate at any t, near or far."""
        return cls([far_pillar], [rate])

    def discount_factor(self, t: float) -> float:
        """DF(t): today's value of $1 received at time t (in years)."""
        if t <= 0:
            return 1.0  # $1 today is worth $1 today
        if t <= self.times[0]:
            # Before the first pillar: interpolate between (0, DF=1) and
            # the first known pillar. In ln(DF) space that's a straight
            # line from 0 to self._log_df[0].
            log_df = self._log_df[0] * (t / self.times[0])
            return float(np.exp(log_df))
        if t >= self.times[-1]:
            # Beyond the last pillar there's no more market data, so we
            # just hold the last known zero rate flat rather than
            # guessing at a trend.
            r_last = self.zero_rates[-1]
            return float(np.exp(-r_last * t))
        # Normal case: t falls between two known pillars. Find which
        # pair, then draw a straight line between them in ln(DF) space
        # (log-linear interpolation, see the comment in __init__).
        idx = int(np.searchsorted(self.times, t))
        t0, t1 = self.times[idx - 1], self.times[idx]
        y0, y1 = self._log_df[idx - 1], self._log_df[idx]
        log_df = y0 + (t - t0) / (t1 - t0) * (y1 - y0)
        return float(np.exp(log_df))

    def zero_rate(self, t: float) -> float:
        """The "zero rate" for maturity t: the continuously-compounded
        rate that turns $1 today into 1/DF(t) dollars at time t. Every
        discount factor implies exactly one zero rate and vice versa --
        this is just DF(t) run backwards through r = -ln(DF)/t."""
        if t <= 0:
            return float(self.zero_rates[0])
        return -np.log(self.discount_factor(t)) / t

    def forward_rate(self, t1: float, t2: float) -> float:
        """The rate implied for the period FROM t1 TO t2 (not from today).
        E.g. forward_rate(1, 2) is "the 1-year rate, one year from now,
        as implied by today's curve" -- what a 1x2 FRA would reference."""
        if t2 <= t1:
            raise ValueError("t2 must be > t1")
        return (np.log(self.discount_factor(t1)) - np.log(self.discount_factor(t2))) / (t2 - t1)

    def bump(self, delta: float) -> "DiscountCurve":
        """Return a new curve with every zero rate shifted by `delta`
        (a parallel shift, e.g. delta=0.0001 for "+1 basis point").
        This is the building block for all the risk numbers in risk.py:
        reprice a bond on the bumped curve, compare to the price on the
        original curve, and the difference tells you the bond's rate
        sensitivity. The original curve is left untouched -- this always
        returns a brand new object."""
        return DiscountCurve(self.times, self.zero_rates + delta)
