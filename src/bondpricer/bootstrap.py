"""Sequential curve bootstrap from money-market deposits and par swaps.

"Bootstrapping" means building the discount curve one pillar at a time,
shortest maturity first, using each new market quote to solve for exactly
one new unknown. It works because of the order: by the time you get to,
say, the 3-year swap, you already know the discount factors for every
payment date up to 2 years (from the deposits and earlier swaps already
solved) -- so the 3-year swap's pricing equation has only ONE unknown
left, the discount factor at year 3, and you can solve for it directly.
Do this pillar by pillar and the whole curve falls out.

Deposits solve the short end directly (simple-rate discounting -- no
bootstrapping needed, it's a single quote in, single discount factor
out). Swap pillars are solved sequentially in increasing tenor order:
the fixed-leg value up to (but excluding) the swap's own maturity is
read off an interim curve built from whatever pillars have been solved
so far (interpolating where a payment date doesn't land exactly on an
existing pillar), then the par-swap condition is solved for the one
remaining unknown discount factor at the swap's maturity.
"""
from dataclasses import dataclass

import numpy as np

from .curve import DiscountCurve


@dataclass
class Deposit:
    """A simple money-market deposit quote, e.g. "6-month deposit at
    3.50%". These anchor the short end of the curve (out to about 1
    year), where compounding doesn't matter much and a simple-interest
    formula is standard."""
    tenor: float  # years
    rate: float  # simple rate over `tenor`


@dataclass
class Swap:
    """An interest-rate swap quote, e.g. "5-year swap at 3.95% fixed".
    Swaps anchor the curve beyond where deposits are quoted (1 year and
    out), because they're much more liquid at longer maturities than
    deposits are."""
    tenor: float  # years
    fixed_rate: float
    frequency: int = 1  # fixed-leg payments per year


def bootstrap_curve(deposits: list, swaps: list) -> DiscountCurve:
    """Build a full DiscountCurve from a set of deposit and swap quotes.

    The two instrument types are solved differently because they work
    differently in the market: a deposit is a single cash flow at a
    single date (easy, closed-form), while a swap only tells you about
    the NET of several cash flows (its fixed leg vs. its floating leg),
    which is why it needs the sequential/bootstrapped approach.
    """
    pillar_times: list = []
    pillar_dfs: list = []

    # --- Short end: deposits, solved directly -----------------------
    # A deposit of rate R over tenor T means: invest $1 today, get back
    # $1 * (1 + R*T) at time T. Flip that around to find out what $1 at
    # time T is worth today: DF = 1 / (1 + R*T).
    for dep in sorted(deposits, key=lambda d: d.tenor):
        df = 1.0 / (1.0 + dep.rate * dep.tenor)
        pillar_times.append(dep.tenor)
        pillar_dfs.append(df)

    # --- Longer end: swaps, solved one at a time ---------------------
    for swp in sorted(swaps, key=lambda s: s.tenor):
        tau = 1.0 / swp.frequency
        n_periods = round(swp.tenor * swp.frequency)
        if abs(n_periods - swp.tenor * swp.frequency) > 1e-9:
            raise ValueError("swap tenor must be an integer number of periods at its frequency")
        # All of this swap's fixed-leg payment dates, e.g. a 3Y annual
        # swap pays at t = 1, 2, 3.
        payment_times = [tau * k for k in range(1, n_periods + 1)]

        # Build a temporary curve out of whatever pillars are already
        # known (earlier deposits/swaps), so we can look up (or
        # interpolate) the discount factor at every payment date EXCEPT
        # the swap's own maturity -- that one is still unknown.
        interim = _curve_from_pillars(pillar_times, pillar_dfs)
        known_sum = sum(tau * interim.discount_factor(t) for t in payment_times[:-1])

        # Par-swap condition: the fixed leg must equal the floating leg
        # (which is worth 1 - DF(maturity) for a standard swap). That
        # is: fixed_rate * (known_sum + tau * DF(maturity)) = 1 - DF(maturity).
        # Rearranging for the one unknown, DF(maturity), gives this formula.
        df_final = (1.0 - swp.fixed_rate * known_sum) / (1.0 + swp.fixed_rate * tau)
        pillar_times.append(swp.tenor)
        pillar_dfs.append(df_final)

    order = np.argsort(pillar_times)
    times_sorted = np.array(pillar_times)[order]
    dfs_sorted = np.array(pillar_dfs)[order]
    return DiscountCurve.from_discount_factors(times_sorted, dfs_sorted)


def _curve_from_pillars(times: list, dfs: list) -> DiscountCurve:
    """Small helper: wrap whatever pillars have been solved so far into
    a real DiscountCurve, purely so we can reuse its interpolation logic
    mid-bootstrap instead of duplicating it here."""
    order = np.argsort(times)
    times_sorted = np.array(times)[order]
    dfs_sorted = np.array(dfs)[order]
    return DiscountCurve.from_discount_factors(times_sorted, dfs_sorted)


def par_swap_rate(curve: DiscountCurve, tenor: float, frequency: int = 1) -> float:
    """The inverse of the swap-bootstrapping step above: given a
    finished curve, what fixed rate would make a par swap of this
    tenor/frequency worth exactly zero today? Mainly useful for
    validation -- if you bootstrap a curve FROM a swap quote, then ask
    this function for that same swap's par rate, you should get your
    original quote back (see tests/test_bootstrap.py)."""
    tau = 1.0 / frequency
    n_periods = round(tenor * frequency)
    payment_times = [tau * k for k in range(1, n_periods + 1)]
    annuity = sum(tau * curve.discount_factor(t) for t in payment_times)
    return (1.0 - curve.discount_factor(tenor)) / annuity
