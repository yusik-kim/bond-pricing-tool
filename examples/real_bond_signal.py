"""Real bond, real price, buy/sell signal: fetch a currently-traded bond by
ISIN from Deutsche Boerse, price it through this engine, and show whether
it looks cheap or rich versus the tool's own curve.

Requires network access and Playwright's Chromium browser
(pip install -r requirements.txt && playwright install chromium).
Not part of `pytest tests/` for the same reason examples/validate_live.py
isn't -- it depends on live, external, changing data.

Run with:
    .venv/Scripts/python examples/real_bond_signal.py [ISIN]
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bondpricer.bond import Bond
from bondpricer.dbag_lookup import fetch_bond_by_isin
from bondpricer.marketdata import fetch_ecb_spot_curve
from bondpricer.spread import z_spread

SIGNAL_THRESHOLD_BP = 5.0

DEFAULT_ISIN = "DE0001102424"  # a German Bund, priced almost exactly off the ECB AAA curve


def main():
    isin = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_ISIN
    valuation_date = date.today()

    print(f"Fetching {isin} from Deutsche Boerse...")
    quote = fetch_bond_by_isin(isin)
    print(f"  {quote.name}")
    print(f"  Issuer: {quote.issuer} ({quote.currency})")
    print(f"  Coupon: {quote.coupon_rate * 100:.3f}%  Maturity: {quote.maturity_date}")
    print(f"  Market price (prev. close): {quote.closing_price_prev_day:.3f}  (as of {quote.as_of})")

    print("\nFetching live ECB curve...")
    curve = fetch_ecb_spot_curve()

    bond = Bond(
        face=quote.face,
        coupon_rate=quote.coupon_rate,
        issue_date=quote.issue_date,
        maturity_date=quote.maturity_date,
        frequency=quote.frequency,
    )
    fair_value = bond.fair_value(curve, valuation_date)
    z_bp = z_spread(bond, quote.closing_price_prev_day, curve, valuation_date) * 1e4

    #print(bond)
    print(f"\nFair value:    {fair_value:.4f}")
    print(f"Market price:  {quote.closing_price_prev_day:.4f}")
    print(f"Z-spread:      {z_bp:+.2f} bp")

    if z_bp > SIGNAL_THRESHOLD_BP:
        print(f"\nSignal: CHEAP (illustrative, not investment advice)")
    elif z_bp < -SIGNAL_THRESHOLD_BP:
        print(f"\nSignal: RICH (illustrative, not investment advice)")
    else:
        print(f"\nSignal: FAIR (within {SIGNAL_THRESHOLD_BP:.0f}bp of the curve)")


if __name__ == "__main__":
    main()
