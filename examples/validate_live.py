"""Live validation: fetch today's real euro curve from the ECB, price the
demo bond off it through both our engine and QuantLib, and compare.

Requires network access and QuantLib (pip install -r requirements-dev.txt).
Not part of `pytest tests/` for exactly those reasons -- see
tests/test_quantlib_validation.py for the always-runnable offline version
of this same check.

Run with:
    .venv/Scripts/python examples/validate_live.py
"""
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bondpricer.bond import Bond
from bondpricer.marketdata import fetch_ecb_spot_curve
from bondpricer.quantlib_compare import quantlib_fair_value

VALUATION_DATE = date.today()


def main():
    print(f"Fetching live euro area AAA spot curve from ECB SDW (as of ~{VALUATION_DATE - timedelta(days=1)})...")
    curve = fetch_ecb_spot_curve()

    print("\nLive curve (continuously-compounded zero rates):")
    for t in curve.times:
        print(f"  {t:>5.2f}Y  z = {curve.zero_rate(t) * 100:6.4f}%")

    bond = Bond(
        face=100.0,
        coupon_rate=0.04,
        issue_date=VALUATION_DATE,
        maturity_date=VALUATION_DATE.replace(year=VALUATION_DATE.year + 5),
        frequency=2,
    )
    print(f"\nBond: 5Y 4.00% semiannual, face 100, priced as of {VALUATION_DATE}")

    ours = bond.fair_value(curve, VALUATION_DATE)
    theirs = quantlib_fair_value(bond, curve, VALUATION_DATE)
    diff = ours - theirs
    rel_diff = diff / theirs

    print(f"\n{'Engine':<20}{'Fair value':>14}")
    print(f"{'-' * 34}")
    print(f"{'This tool':<20}{ours:>14.6f}")
    print(f"{'QuantLib':<20}{theirs:>14.6f}")
    print(f"{'-' * 34}")
    print(f"{'Difference':<20}{diff:>14.2e}   ({rel_diff:.2e} relative)")


if __name__ == "__main__":
    main()
