"""Bond Pricing Tool -- Streamlit UI.

Wires the existing engine (bond.py, curve.py, marketdata.py, spread.py,
risk.py, dbag_lookup.py) to widgets. No new pricing logic lives here --
every number shown is computed by the same functions examples/demo.py
and examples/real_bond_signal.py already use and tests/ already verifies.

This UI only prices real bonds fetched by ISIN -- the hypothetical
"type in any face/coupon/maturity" and "type in a manual curve" paths
from earlier versions are still available as library building blocks
(see examples/demo.py), just not exposed here, since they were purely
illustrative and not the point of a public-facing tool.

Currently EUR-only: every bond here is priced off the ECB AAA euro
curve, so only EUR-denominated bonds are meaningful to price here.

Run with:
    .venv/Scripts/python.exe -m streamlit run app.py
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import pandas as pd
import streamlit as st

from bondpricer.bond import Bond
from bondpricer.curve import DiscountCurve
from bondpricer.dbag_lookup import fetch_bond_by_isin
from bondpricer.marketdata import fetch_ecb_spot_curve
from bondpricer.plotting import ecb_style_curve_chart
from bondpricer.risk import convexity, dv01, modified_duration
from bondpricer.spread import z_spread

FREQUENCY_NAMES = {1: "Annual", 2: "Semiannual", 4: "Quarterly", 12: "Monthly"}
SHOCKS_BP = [-100, -50, -25, -1, 0, 1, 25, 50, 100]
SIGNAL_THRESHOLD_BP = 5.0  # Z-spread magnitude below this reads as "fair" rather than cheap/rich

# Curated, deliberately AAA-only presets (current German federal bond
# benchmarks, from Deutsche Finanzagentur) -- staying AAA avoids offering
# a one-click path into the credit-quality mismatch this tool doesn't
# guard against (see docs/GUIDE.md's "Real bond lookup and signal").
PRESET_BONDS = {
    "10Y Bund (Bund10) — DE000BU2Z072": "DE000BU2Z072",
    "20Y Bund (Bund20) — DE000BU2T000": "DE000BU2T000",
    "30Y Bund (Bund30) — DE000BU2D012": "DE000BU2D012",
    "Manual ISIN": None,
}

# Always fetch the short/medium ladder; extend to 15Y/20Y/30Y only as far
# as the selected bond's own maturity actually needs, so a 2Y note isn't
# priced off a curve that reaches to 30Y for no reason, and a 30Y bond
# isn't priced off one that stops at 10Y and has to extrapolate flat for
# the last two-thirds of its life.
BASE_TENORS = ("3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y")


def _tenors_for_maturity(years_to_maturity: float) -> tuple:
    if years_to_maturity > 20:
        return BASE_TENORS + ("15Y", "20Y", "30Y")
    if years_to_maturity > 15:
        return BASE_TENORS + ("15Y", "20Y")
    if years_to_maturity > 10:
        return BASE_TENORS + ("15Y",)
    return BASE_TENORS


@st.cache_data(ttl=3600, show_spinner="Fetching live ECB curve...")
def _load_live_curve(tenors: tuple) -> DiscountCurve:
    return fetch_ecb_spot_curve(tenors=list(tenors))


@st.cache_data(ttl=1800, show_spinner="Fetching real bond from Deutsche Boerse...")
def _fetch_real_bond(isin: str):
    return fetch_bond_by_isin(isin)


st.set_page_config(page_title="Bond Pricing Tool", page_icon="📈", layout="wide")

# ---- Sidebar: bond ---------------------------------------------------------
st.sidebar.header("Bond")
choice = st.sidebar.selectbox("Choose a bond", list(PRESET_BONDS))
if PRESET_BONDS[choice] is None:
    isin_input = st.sidebar.text_input("ISIN", value="DE0001102424")
    is_curated = False
else:
    isin_input = PRESET_BONDS[choice]
    st.sidebar.caption(f"ISIN: `{isin_input}`")
    is_curated = True

st.sidebar.markdown("[Find more bonds on Deutsche Börse →](https://live.deutsche-boerse.com/bonds/search)")
st.sidebar.caption("Only bonds listed there can be looked up here.")

if st.sidebar.button("🔄 Refresh price"):
    _fetch_real_bond.clear()
    st.rerun()
try:
    quote = _fetch_real_bond(isin_input)
except ValueError as exc:
    st.sidebar.error(f"{exc}\n\nCheck the ISIN and try again.")
    st.stop()
st.sidebar.caption(f"Loaded: **{quote.name}**")

# Pricing is always "as of today" -- kept separate from the bond's own
# issue date, which is normally years in the past for a real bond.
valuation_date = date.today()
years_to_maturity = (quote.maturity_date - valuation_date).days / 365.0

# ---- Sidebar: curve ---------------------------------------------------------
st.sidebar.header("Curve")
if st.sidebar.button("🔄 Refresh live curve"):
    _load_live_curve.clear()
    st.rerun()
tenors = _tenors_for_maturity(years_to_maturity)
try:
    curve_obj = _load_live_curve(tenors)
except RuntimeError as exc:
    st.sidebar.error(f"Could not fetch the live curve: {exc}")
    st.stop()

# ---- Main panel -----------------------------------------------------------
st.title("Bond Pricing Tool")
st.caption(
    "A from-scratch bond pricing and risk engine. Fixed-rate bullet bond, "
    "ACT/ACT ICMA accrual, continuously-compounded curve."
)

st.subheader(quote.name)
info_cols = st.columns(4)
info_cols[0].metric("Coupon", f"{quote.coupon_rate * 100:.3f}%")
info_cols[1].metric("Maturity", quote.maturity_date.strftime("%Y-%m-%d"))
info_cols[2].metric("Frequency", FREQUENCY_NAMES.get(quote.frequency, str(quote.frequency)))
info_cols[3].metric("Market price", f"{quote.closing_price_prev_day:.3f}")

rating_note = "AAA (curated preset)" if is_curated else "not available from this data source"
st.caption(
    f"Issuer: {quote.issuer} · {quote.currency} · Issue date: {quote.issue_date} · "
    f"as of {quote.as_of} · last price {quote.last_price:.3f} · Credit rating: {rating_note}"
)

try:
    bond_obj = Bond(
        face=quote.face,
        coupon_rate=quote.coupon_rate,
        issue_date=quote.issue_date,
        maturity_date=quote.maturity_date,
        frequency=quote.frequency,
    )
except ValueError as exc:
    st.error(f"Invalid bond: {exc}")
    st.stop()

fair_value = bond_obj.fair_value(curve_obj, valuation_date)
market_price = quote.closing_price_prev_day

metric_cols = st.columns(5)
metric_cols[0].metric("Fair value", f"{fair_value:,.4f}")
try:
    z = z_spread(bond_obj, market_price, curve_obj, valuation_date)
    z_bp = z * 1e4
    metric_cols[1].metric("Z-spread", f"{z_bp:,.2f} bp")
except RuntimeError as exc:
    z_bp = None
    metric_cols[1].metric("Z-spread", "n/a")
    st.warning(f"Z-spread did not converge: {exc}")
metric_cols[2].metric("DV01", f"{dv01(bond_obj, curve_obj, valuation_date):,.4f}")
metric_cols[3].metric("Mod. duration", f"{modified_duration(bond_obj, curve_obj, valuation_date):,.3f}")
metric_cols[4].metric("Convexity", f"{convexity(bond_obj, curve_obj, valuation_date):,.3f}")

if z_bp is not None:
    if z_bp > SIGNAL_THRESHOLD_BP:
        st.success(
            f"**Signal: Cheap** — trading {z_bp:.1f}bp above the curve "
            f"(fair value {fair_value:,.3f} vs. market price {market_price:,.3f}). "
            "Illustrative signal versus this tool's own curve, not investment advice."
        )
    elif z_bp < -SIGNAL_THRESHOLD_BP:
        st.error(
            f"**Signal: Rich** — trading {abs(z_bp):.1f}bp below the curve "
            f"(fair value {fair_value:,.3f} vs. market price {market_price:,.3f}). "
            "Illustrative signal versus this tool's own curve, not investment advice."
        )
    else:
        st.info(f"**Signal: Fair** — within {SIGNAL_THRESHOLD_BP:.0f}bp of the curve.")

st.subheader("Discount curve (input)")
st.plotly_chart(
    ecb_style_curve_chart(curve_obj, title="ECB AAA euro area spot curve"), width="stretch"
)

st.subheader("Rate-shock scenario")
shock_fair_values = [
    bond_obj.fair_value(curve_obj.bump(bp * 1e-4), valuation_date) for bp in SHOCKS_BP
]
shock_table = pd.DataFrame(
    {
        "Shock": [f"{bp:+d}bp" for bp in SHOCKS_BP],
        "Fair value": shock_fair_values,
        "vs. base": [fv - fair_value for fv in shock_fair_values],
    }
)
st.dataframe(shock_table, hide_index=True, width="stretch")
