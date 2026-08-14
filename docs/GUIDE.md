# Bond Pricing Tool — Field Guide

A from-scratch bond pricing and risk engine, explained in plain language — what each term means and how the code pieces fit together.

## What this tool does

This is a small bond pricing and risk engine written from scratch in Python — no black-box pricing library involved. Give it a discount curve (built from real market quotes) and a bond's terms, and it tells you three things: what the bond is worth today, how rich or cheap it looks against the current market, and how much its price would move if interest rates moved.

Every formula is implemented directly and is short enough to read top to bottom, which is the whole point — you can trace any number it prints back to the exact lines of code that produced it. The one exception is [QuantLib](https://www.quantlib.org/), used only to independently validate the results (see [Validation](#validation) below), never as the pricing engine itself.

## Concepts: the vocabulary, in plain language

Terms that show up constantly in the code and the finance around it, each tied back to where it lives.

**MVP**
"Minimum Viable Product" — the smallest version of something that still works end to end. The first version of this tool (a bond priced off a hand-typed curve, no bootstrapping, no risk) was the MVP: just enough to prove the core formula works before building anything else on top.

**Discount factor (DF)** — `curve.py: discount_factor()`
How much $1 paid in the future is worth today. DF(2y) = 0.94 means $1 two years from now is worth 94 cents today. Every price in this tool is built by multiplying future cash flows by their discount factors and adding the results up.

**ln(DF) & log-linear interpolation** — `curve.py: DiscountCurve._log_df`
ln(DF) is just the natural log of the discount factor. Connecting known points with a straight line in ln(DF)-space (instead of DF-space) avoids ugly kinks in the implied interest rate. It's also convenient: with continuous compounding DF(t) = e^(−r·t), so ln(DF(t)) = −r·t — a straight line — which makes recovering the rate a one-line calculation.

**Yield curve / discount curve** — `curve.py: DiscountCurve`
A curve that maps time → interest rate. Feed it a maturity, get back the rate to use for discounting a cash flow landing on that date. "Yield curve" is the everyday name; this code calls the class `DiscountCurve` because that's literally what it produces.

**Pillar** — `curve.py: DiscountCurve.times`
One of the curve's known anchor points — a specific maturity where real market data gives an exact discount factor, from a deposit or swap quote (or a published spot rate). Everything between pillars is interpolated; everything past the last one is extrapolated flat.

**Zero rate** — `curve.py: zero_rate()`
The rate on a single lump-sum investment held from today to time t, with nothing paid in between — like a zero-coupon bond, hence the name. It's the common unit every curve reduces to, no matter which instruments were used to build it.

**Swap pillar** — `bootstrap.py: Swap`
A pillar (above) whose discount factor was solved from a swap's quoted fixed rate rather than a deposit rate — normally the longer-dated end of the curve, since swaps trade out further than simple deposits do.

**Bootstrapping** — `bootstrap.py: bootstrap_curve()`
Building a discount curve one pillar at a time, shortest maturity first. Once every earlier pillar is known, each new instrument's price has exactly one unknown left — the discount factor at its own maturity — so pillars are solved in sequence rather than all at once.

**Z-spread** — `spread.py: z_spread()`
The constant spread you'd have to add to every point on the discount curve to make its predicted price match the bond's actual market price. Positive Z-spread means the bond trades cheap versus the curve; negative means it trades rich.

**Bump-and-reprice** — `risk.py`
The brute-force way to measure sensitivity: shift the whole curve by a tiny amount (1 basis point = 0.01%), reprice the bond, and see how much the price moved. Every risk number here is computed this way rather than with a closed-form shortcut.

**DV01** — `risk.py: dv01()`
**D**ollar **V**alue of a **01** — literally the dollar change in the bond's price for a 1 basis point (0.01%) move in rates. DV01 = 0.046 means a 1bp rate rise costs about 4.6 cents per $100 of face value.

**Modified duration** — `risk.py: modified_duration()`
The same sensitivity as DV01, but expressed as a percentage instead of a dollar amount: roughly "if rates rise 1%, the price falls by about this many percent." A bigger number means more exposure to rate moves.

**Convexity** — `risk.py: convexity()`
How much modified duration itself changes as rates move — the curvature in the price/rate relationship. For an ordinary bond it's a small bonus: real losses on a rate rise are a bit smaller than duration alone predicts, and real gains on a rate fall are a bit bigger.

## Architecture: which code calls which

Solid arrows are Python imports (`from .module import ...`). Dashed arrows are calls made at runtime on whatever `bond` or `curve` object gets passed in — no import required. Most of this codebase is wired together by *passing objects around*, not by files importing each other, which is why `risk.py` and `spread.py` never import `bond.py` or `curve.py` at all — they just call methods on whatever object is handed to them.

```mermaid
flowchart TB
    demo["examples/demo.py<br/>(orchestrates a run)"]
    bootstrap["bootstrap.py<br/>Deposit, Swap,<br/>bootstrap_curve()"]
    bondpy["bond.py<br/>Bond, cash_flows(),<br/>fair_value()"]
    spread["spread.py<br/>z_spread()"]
    risk["risk.py<br/>dv01(), duration(),<br/>convexity()"]
    curve["curve.py<br/>DiscountCurve (hub)"]
    daycount["daycount.py<br/>year_fraction(), act365f()"]

    demo -->|import| bootstrap
    demo -->|import| bondpy
    demo -->|import| spread
    demo -->|import| risk
    bootstrap -->|"import + build curve"| curve
    bondpy -->|import| daycount
    spread -->|import| daycount

    bondpy -.->|discount_factor t| curve
    spread -.->|cash_flows| bondpy
    spread -.->|zero_rate t| curve
    risk -.->|fair_value curve| bondpy
    risk -.->|"bump ±1bp"| curve

    style curve fill:#3e70a2,color:#fff,stroke:#2b527a
```

Two more modules sit on top of this core, each isolating an external dependency so nothing else in the package needs to know about it:

- **`marketdata.py`** imports only `curve.py` — fetches a live discount curve from the ECB Statistical Data Warehouse and returns a `DiscountCurve`, the same object type `bootstrap.py` produces.
- **`quantlib_compare.py`** imports `bond.py` and `curve.py` plus the external `QuantLib` package — the only place in the codebase QuantLib is imported at all.
- **`plotting.py`** and **`app.py`** (project root) wire the whole engine to a [Streamlit](https://streamlit.io/) UI — `app.py` contains no pricing logic of its own, it only calls the functions above and displays the results.

## One bond, start to finish

The sequence `examples/demo.py` actually runs, in order:

1. **Market quotes go in.** Two deposit rates and four swap rates are handed to `bootstrap_curve()` in `bootstrap.py` as `Deposit` and `Swap` objects.
2. **The curve comes out.** `bootstrap_curve()` solves each pillar's discount factor in order, shortest maturity first, and returns a `DiscountCurve` — an object that knows the zero rate at every pillar and how to interpolate between them.
3. **The bond is defined.** A `Bond` is built from a face value, coupon rate, coupon frequency, and issue/maturity dates. Nothing is priced yet — this step only fixes the cash-flow schedule.
4. **Fair value is computed.** `bond.fair_value(curve)` walks every future cash flow, looks up its discount factor on the curve, multiplies, and adds the results up.
5. **Rich or cheap?** Given the bond's actual market price, `z_spread()` in `spread.py` solves for the constant spread that reconciles fair value with market price — positive means cheap, negative means rich.
6. **Risk is measured.** `risk.py` bumps the curve up and down by 1 basis point and reprices the bond each time. DV01, modified duration, and convexity all fall out of those three prices.

## Validation

`examples/validate_live.py` runs the same pipeline against **live** data instead of hand-typed quotes:

1. `marketdata.fetch_ecb_spot_curve()` pulls the euro area AAA government bond spot-rate curve straight from ECB SDW's public API (continuously-compounded zero rates, no API key required).
2. A bond is priced off that live curve through this engine.
3. The same bond, on the same curve, is priced a second time through `quantlib_compare.quantlib_fair_value()` — an independent QuantLib construction of the equivalent curve and bond.
4. The two fair values are compared. On a recent run they agreed to **6.9 × 10⁻⁷ relative difference** (see `tests/test_quantlib_validation.py` for the permanent, offline version of this same check).

## File map

| File | Holds | Key names |
|---|---|---|
| `daycount.py` | Day-count conventions — how big a coupon accrual is over a given date range | `year_fraction()`, `act365f()`, `act360()`, `thirty360()`, `act_act_icma()` |
| `curve.py` | The discount curve itself | `DiscountCurve`, `discount_factor()`, `zero_rate()`, `forward_rate()`, `bump()` |
| `bond.py` | A fixed-rate bullet bond's schedule and pricing | `Bond`, `cash_flows()`, `fair_value()` |
| `bootstrap.py` | Building a curve from deposit and swap quotes | `Deposit`, `Swap`, `bootstrap_curve()`, `par_swap_rate()` |
| `spread.py` | Rich/cheap analysis versus a market price | `z_spread()`, `price_with_spread()` |
| `risk.py` | Sensitivity to interest rate moves | `dv01()`, `modified_duration()`, `convexity()` |
| `marketdata.py` | Live curve data from the ECB | `fetch_ecb_spot_curve()` |
| `quantlib_compare.py` | Independent QuantLib cross-check | `quantlib_fair_value()`, `build_quantlib_curve()`, `build_quantlib_bond()` |
| `plotting.py` | Chart builders for the UI | `ecb_style_curve_chart()`, `ecb_style_shock_chart()` |
| `examples/demo.py` | End-to-end example: static quotes → curve → price → spread → risk | `main()` |
| `examples/validate_live.py` | End-to-end example against live data + QuantLib | `main()` |
| `app.py` | Streamlit UI | — |

## Try it yourself

From the project root, with the virtual environment active:

```bash
# run the test suite
python -m pytest tests/ -v

# run the end-to-end example (static curve)
python examples/demo.py

# run the end-to-end example against live data + QuantLib
python examples/validate_live.py

# launch the UI
python -m streamlit run app.py
```
