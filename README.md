# Bond Pricing Tool

A small, from-scratch bond pricing and risk engine in Python — no black-box pricing library involved. It builds a discount curve, prices a fixed-rate bond off it, tells you how rich or cheap the bond looks against a market price (Z-spread), and measures interest-rate risk (DV01, modified duration, convexity). Its output is independently cross-checked against [QuantLib](https://www.quantlib.org/), and it can pull a live discount curve straight from the ECB's public data API.

For a plain-language walkthrough of every concept and how the modules fit together, see **[docs/GUIDE.md](docs/GUIDE.md)**.

## Features

- **Curve construction** — sequential bootstrapping from deposit and swap quotes, with log-linear interpolation on discount factors (`bootstrap.py`, `curve.py`)
- **Bond pricing** — fixed-rate bullet bonds, ACT/ACT ICMA accrual, continuously-compounded discounting (`bond.py`)
- **Z-spread** — solves for the constant spread that reconciles fair value with an observed market price (`spread.py`)
- **Risk** — DV01, modified duration, convexity, all via bump-and-reprice (`risk.py`)
- **Live data** — pulls the euro area AAA government bond spot-rate curve from the ECB Statistical Data Warehouse, no API key required (`marketdata.py`)
- **Independent validation** — the same bond, priced on the same curve, cross-checked against QuantLib-Python (`quantlib_compare.py`)
- **UI** — a Streamlit app for interactively pricing a bond off a live or manually-edited curve (`app.py`)

## Quickstart

```bash
git clone <this-repo-url>
cd bond-pricing-tool

python -m venv .venv
source .venv/Scripts/activate      # Windows Git Bash / macOS / Linux
# .venv\Scripts\activate.bat       # Windows cmd
# .venv\Scripts\Activate.ps1       # Windows PowerShell

pip install -r requirements.txt
pytest tests/ -v
```

Then try any of:

```bash
python examples/demo.py            # static curve -> price -> Z-spread -> risk
python -m streamlit run app.py     # interactive UI
```

QuantLib is a separate, optional dependency (only needed to run the live validation script or reproduce the QuantLib regression test):

```bash
pip install -r requirements-dev.txt
python examples/validate_live.py   # live ECB curve, priced through this engine AND QuantLib
```

## Project structure

```
.
├── src/bondpricer/
│   ├── daycount.py          # day-count conventions (ACT/ACT ICMA, ACT/360, ACT/365F, 30/360)
│   ├── curve.py             # DiscountCurve: log-linear interpolation, zero rates, forward rates
│   ├── bond.py               # Bond: cash-flow schedule, fair_value()
│   ├── bootstrap.py         # sequential curve bootstrap from Deposit/Swap quotes
│   ├── spread.py             # z_spread() — rich/cheap analysis
│   ├── risk.py                # dv01(), modified_duration(), convexity()
│   ├── marketdata.py        # live ECB curve fetch
│   ├── quantlib_compare.py  # independent QuantLib cross-check
│   └── plotting.py          # chart builders for the UI
├── tests/                    # pytest suite (offline, no network required)
├── examples/
│   ├── demo.py               # end-to-end example, static curve
│   └── validate_live.py     # end-to-end example, live curve + QuantLib validation
├── app.py                    # Streamlit UI
├── docs/GUIDE.md             # concept glossary + architecture walkthrough
├── requirements.txt          # numpy, scipy, pandas, pytest, streamlit, plotly
└── requirements-dev.txt      # QuantLib (validation only, not needed to run the engine)
```

## Validation

`tests/test_quantlib_validation.py` prices several bonds through this engine and through an independently-constructed QuantLib curve/bond, on a fixed offline snapshot curve, and asserts they agree to within `1e-5` relative tolerance. On a recent live run (`examples/validate_live.py`, real ECB data) the two engines agreed to **6.9 × 10⁻⁷ relative difference**.

## License

[MIT](LICENSE)
