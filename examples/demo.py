"""End-to-end walkthrough: bootstrap a curve, price a bond, solve its Z-spread,
and print a risk table. Run with:

    .venv/Scripts/python examples/demo.py
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bondpricer.bond import Bond
from bondpricer.bootstrap import Deposit, Swap, bootstrap_curve
from bondpricer.risk import convexity, dv01, modified_duration
from bondpricer.spread import z_spread

VALUATION_DATE = date(2026, 8, 13)


def main():
    # 1. Bootstrap the discount curve from deposits + par swaps.
    deposits = [Deposit(tenor=0.5, rate=0.0350), Deposit(tenor=1.0, rate=0.0360)]
    swaps = [
        Swap(tenor=2.0, fixed_rate=0.0380),
        Swap(tenor=3.0, fixed_rate=0.0385),
        Swap(tenor=4.0, fixed_rate=0.0390),
        Swap(tenor=5.0, fixed_rate=0.0395),
    ]
    curve = bootstrap_curve(deposits, swaps)

    print("Bootstrapped zero curve (continuously compounded):")
    for t in curve.times:
        print(f"  {t:>4.1f}Y  z = {curve.zero_rate(t) * 100:6.3f}%")

    # 2. Price a bond off the curve.
    bond = Bond(
        face=100.0,
        coupon_rate=0.04,
        issue_date=VALUATION_DATE,
        maturity_date=date(2031, 8, 13),
        frequency=2,
    )
    fair_value = bond.fair_value(curve, VALUATION_DATE)
    print(f"\nBond: 5Y 4.00% semiannual, face 100")
    print(f"Fair value: {fair_value:.4f}")

    # 3. Solve the Z-spread against an observed market price.
    market_price = fair_value - 0.75  # bond trades slightly cheap
    z = z_spread(bond, market_price, curve, VALUATION_DATE)
    print(f"Market price: {market_price:.4f}  ->  Z-spread: {z * 1e4:.2f} bp")

    # 4. Risk metrics.
    d = dv01(bond, curve, VALUATION_DATE)
    dur = modified_duration(bond, curve, VALUATION_DATE)
    conv = convexity(bond, curve, VALUATION_DATE)
    print(f"\nDV01:               {d:.4f}")
    print(f"Modified duration:   {dur:.4f}")
    print(f"Convexity:           {conv:.4f}")

    print("\n1bp/100bp rate-shock scenario table:")
    print(f"{'Shock':>8}  {'Fair Value':>12}  {'Delta FV':>10}")
    for bp in [-100, -50, -25, -1, 0, 1, 25, 50, 100]:
        bumped_curve = curve.bump(bp * 1e-4)
        fv = bond.fair_value(bumped_curve, VALUATION_DATE)
        print(f"{bp:>+6}bp  {fv:>12.4f}  {fv - fair_value:>+10.4f}")


if __name__ == "__main__":
    main()
