"""Z-spread: the "rich or cheap" number.

A bond's fair value (bond.fair_value(curve)) is what the bond SHOULD be
worth given the curve. Its market price is what it's ACTUALLY trading
at. Those two numbers rarely match exactly -- credit risk, liquidity,
supply and demand all push the market price away from the curve's
prediction.

The Z-spread is a single number that explains the whole gap: it's the
constant amount you'd have to add to every zero rate on the curve so
that the curve's predicted price matches the market price exactly. A
positive Z-spread means the market is discounting the bond's cash flows
MORE harshly than the curve alone would -- i.e. the bond is trading
cheap. A negative Z-spread means it's trading rich.
"""
import math
from datetime import date

from scipy.optimize import brentq, newton

from .daycount import act365f


def price_with_spread(bond, curve, z: float, valuation_date: date = None) -> float:
    """Price the bond using curve rate + z at every maturity, instead of
    just the curve rate alone. Setting z=0 gives back the plain
    fair_value(). This is the function z_spread() below searches over,
    trying different z values until the output matches the target
    market price.

    Market Price = sum_i C_i * exp(-(r(t_i) + z) * t_i)
    """
    valuation_date = valuation_date or bond.issue_date
    pv = 0.0
    for cf_date, amount in bond.cash_flows():
        if cf_date <= valuation_date:
            continue
        t = act365f(valuation_date, cf_date)
        r = curve.zero_rate(t)
        pv += amount * math.exp(-(r + z) * t)
    return pv


def z_spread(bond, market_price: float, curve, valuation_date: date = None, x0: float = 0.0) -> float:
    """Solve for the spread z such that price_with_spread(..., z) equals
    market_price. This is a classic "root-finding" problem: we don't
    have a formula to compute z directly, so instead we define
    objective(z) = price_with_spread(z) - market_price (which should be
    zero at the answer) and let scipy search for the z that zeroes it
    out.

    Newton-Raphson (`newton`) is tried first because it converges in
    just a handful of iterations when it works. If it fails to converge
    (can happen with an unlucky starting guess), we fall back to
    `brentq`, a slower but more robust bracketing method that's
    guaranteed to find a root somewhere in [-100%, +100%] spread.
    """
    def objective(z):
        return price_with_spread(bond, curve, z, valuation_date) - market_price

    try:
        return newton(objective, x0, tol=1e-10, maxiter=100)
    except RuntimeError:
        return brentq(objective, -1.0, 1.0, xtol=1e-12)
