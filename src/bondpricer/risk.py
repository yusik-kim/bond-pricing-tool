"""Interest rate risk: how much does this bond's price move if rates move?

Every number in this file is computed the same brute-force way, called
"bump-and-reprice": shift the whole curve by a tiny amount, reprice the
bond on the shifted curve, and compare to the price on the original
curve. No closed-form shortcut, no calculus by hand -- just "change one
input slightly, see what happens to the output". This is slower than an
analytic formula but far less error-prone to implement, and it works
unchanged even if the pricing formula later gets more complicated (e.g.
adding embedded options), which a closed-form duration formula would not.
"""
from datetime import date

ONE_BP = 1e-4  # 1 basis point = 0.01% = 0.0001, the standard "smallest
                # meaningful move" unit in rates markets.


def dv01(bond, curve, valuation_date: date = None, bump: float = ONE_BP) -> float:
    """DV01 = "Dollar Value of a 01" (a 01 being one basis point).

    Plain English: if interest rates rise by 1 basis point (0.01%), how
    many dollars does this bond's price fall by? DV01 = 0.046 means a
    1bp rate rise costs about 4.6 cents per $100 of face value.

    We compute it by literally bumping the curve up by 1bp, repricing,
    and taking the (negated) price change. The sign flip is so that an
    ordinary long bond position -- which loses value when rates rise --
    reports a POSITIVE DV01, matching how traders talk about it ("this
    bond has a DV01 of 450" is a risk size, not a loss).
    """
    base = bond.fair_value(curve, valuation_date)
    bumped = bond.fair_value(curve.bump(bump), valuation_date)
    return -(bumped - base) * (ONE_BP / bump)


def modified_duration(bond, curve, valuation_date: date = None, bump: float = ONE_BP) -> float:
    """Modified duration: the same idea as DV01, but expressed as a
    PERCENTAGE price change instead of a dollar amount, and for a 1%
    (not 1bp) rate move. Roughly: "if rates rise by 1%, the price falls
    by about this many percent." A bond with duration 5 is noticeably
    more rate-sensitive than one with duration 2.

    Computed with a "central difference": bump the curve up AND down by
    the same small amount and compare the two resulting prices. This is
    more accurate than bumping in only one direction, because it cancels
    out most of the curvature (convexity) effect, leaving just the
    straight-line (linear) sensitivity that duration is meant to
    capture.
    """
    base = bond.fair_value(curve, valuation_date)
    up = bond.fair_value(curve.bump(bump), valuation_date)
    down = bond.fair_value(curve.bump(-bump), valuation_date)
    return -(up - down) / (2 * bump * base)


def convexity(bond, curve, valuation_date: date = None, bump: float = ONE_BP) -> float:
    """Convexity: how much modified duration ITSELF changes as rates
    move -- i.e. the curvature of the price/rate relationship, not just
    its slope. Duration alone assumes the relationship is a straight
    line; convexity is the correction for the fact that it's actually
    slightly curved. For a plain bond this curvature works in the
    bondholder's favor: real price gains when rates fall are a bit
    bigger than duration predicts, and real losses when rates rise are a
    bit smaller.

    Uses the same up/down bumps as modified_duration(), combined
    differently: this is the standard finite-difference formula for a
    second derivative (rate of change of the slope), the same way
    duration above is the finite-difference formula for a first
    derivative (the slope itself).
    """
    base = bond.fair_value(curve, valuation_date)
    up = bond.fair_value(curve.bump(bump), valuation_date)
    down = bond.fair_value(curve.bump(-bump), valuation_date)
    return (up - 2 * base + down) / (bump**2 * base)
