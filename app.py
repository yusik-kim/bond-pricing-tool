"""Bond Pricing Tool -- Streamlit UI.

Wires the existing engine (bond.py, curve.py, marketdata.py, spread.py,
risk.py) to widgets. No new pricing logic lives here -- every number
shown is computed by the same functions examples/demo.py already uses
and tests/ already verifies.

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
from bondpricer.marketdata import fetch_ecb_spot_curve
from bondpricer.plotting import ecb_style_curve_chart, ecb_style_shock_chart
from bondpricer.risk import convexity, dv01, modified_duration
from bondpricer.spread import z_spread

FREQUENCY_LABELS = {"Annual": 1, "Semiannual": 2, "Quarterly": 4, "Monthly": 12}
SHOCKS_BP = [-100, -50, -25, -1, 0, 1, 25, 50, 100]

DEFAULT_MANUAL_CURVE = pd.DataFrame(
    {
        "Tenor (years)": [0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 7.0, 10.0],
        "Zero rate (%)": [2.40, 2.50, 2.60, 2.70, 2.75, 2.85, 3.00, 3.20],
    }
)


def _add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # Feb 29 landing on a non-leap year
        return d.replace(year=d.year + years, day=28)


@st.cache_data(ttl=3600, show_spinner="Fetching live ECB curve...")
def _load_live_curve() -> DiscountCurve:
    return fetch_ecb_spot_curve()


st.set_page_config(page_title="Bond Pricing Tool", page_icon="📈", layout="wide")

# ---- Sidebar: curve ---------------------------------------------------
st.sidebar.header("Curve")
curve_source = st.sidebar.radio("Source", ["Live ECB curve", "Manual"], index=0)

if curve_source == "Live ECB curve":
    if st.sidebar.button("🔄 Refresh live curve"):
        _load_live_curve.clear()
        st.rerun()
    try:
        curve_obj = _load_live_curve()
    except RuntimeError as exc:
        st.sidebar.error(f"Could not fetch the live curve: {exc}\n\nTry Manual mode instead.")
        st.stop()
else:
    st.sidebar.caption("Edit tenors/rates directly. Rows can be added or removed.")
    edited = st.sidebar.data_editor(
        DEFAULT_MANUAL_CURVE, num_rows="dynamic", width="stretch", key="manual_curve_editor"
    )
    try:
        pairs = sorted(zip(edited["Tenor (years)"].astype(float), edited["Zero rate (%)"].astype(float) / 100))
        times, rates = zip(*pairs)
        curve_obj = DiscountCurve(list(times), list(rates))
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        st.sidebar.error(f"Invalid curve input: {exc}")
        st.stop()

# ---- Sidebar: bond ------------------------------------------------------
st.sidebar.header("Bond")
face = st.sidebar.number_input("Face value", value=100.0, min_value=0.01, step=10.0)
coupon_pct = st.sidebar.number_input("Coupon rate (%)", value=4.0, min_value=0.0, step=0.25)
valuation_date = st.sidebar.date_input("Issue / valuation date", value=date.today())
years_to_maturity = st.sidebar.slider("Years to maturity", 1, 30, 5)
maturity_date = _add_years(valuation_date, years_to_maturity)
frequency_label = st.sidebar.radio("Coupon frequency", list(FREQUENCY_LABELS), index=1)
frequency = FREQUENCY_LABELS[frequency_label]

st.sidebar.header("Market price (optional)")
has_market_price = st.sidebar.checkbox("I have a market price (for Z-spread)")
market_price = None
if has_market_price:
    market_price = st.sidebar.number_input("Market price", value=100.0, min_value=0.01, step=0.10)

try:
    bond_obj = Bond(
        face=face,
        coupon_rate=coupon_pct / 100,
        issue_date=valuation_date,
        maturity_date=maturity_date,
        frequency=frequency,
    )
except ValueError as exc:
    st.error(f"Invalid bond: {exc}")
    st.stop()

# ---- Main panel -----------------------------------------------------------
st.title("Bond Pricing Tool")
st.caption(
    "A from-scratch bond pricing and risk engine. Fixed-rate bullet bond, "
    "ACT/ACT ICMA accrual, continuously-compounded curve."
)

st.plotly_chart(ecb_style_curve_chart(curve_obj), width="stretch")

fair_value = bond_obj.fair_value(curve_obj, valuation_date)

metric_cols = st.columns(5)
metric_cols[0].metric("Fair value", f"{fair_value:,.4f}")

if market_price is not None:
    try:
        z = z_spread(bond_obj, market_price, curve_obj, valuation_date)
        metric_cols[1].metric("Z-spread", f"{z * 1e4:,.2f} bp")
    except RuntimeError as exc:
        metric_cols[1].metric("Z-spread", "n/a")
        st.warning(f"Z-spread did not converge: {exc}")
else:
    metric_cols[1].metric("Z-spread", "—")

metric_cols[2].metric("DV01", f"{dv01(bond_obj, curve_obj, valuation_date):,.4f}")
metric_cols[3].metric("Mod. duration", f"{modified_duration(bond_obj, curve_obj, valuation_date):,.3f}")
metric_cols[4].metric("Convexity", f"{convexity(bond_obj, curve_obj, valuation_date):,.3f}")

st.subheader("Rate-shock scenario")
shock_fair_values = [
    bond_obj.fair_value(curve_obj.bump(bp * 1e-4), valuation_date) for bp in SHOCKS_BP
]
st.plotly_chart(
    ecb_style_shock_chart(SHOCKS_BP, shock_fair_values, fair_value), width="stretch"
)
shock_table = pd.DataFrame(
    {
        "Shock": [f"{bp:+d}bp" for bp in SHOCKS_BP],
        "Fair value": shock_fair_values,
        "vs. base": [fv - fair_value for fv in shock_fair_values],
    }
)
st.dataframe(shock_table, hide_index=True, width="stretch")
