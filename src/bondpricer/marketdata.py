"""Live market data: pulls a real discount curve instead of typing in numbers by hand.

Source: the ECB's Statistical Data Warehouse (SDW), specifically its
"AAA-rated euro area government bond yield curve" dataset. That series is
published as continuously-compounded spot (zero) rates -- exactly the
representation DiscountCurve already uses internally -- so no bootstrapping
or compounding conversion is needed here: fetch, parse, hand the numbers
straight to DiscountCurve.

No API key is required. One HTTP request returns every requested tenor at
once (the `+`-separated series keys below are SDW's "OR" syntax within a
single dimension).
"""
import csv
import io
import urllib.request
import urllib.error

from .curve import DiscountCurve

SDW_BASE_URL = "https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.{tenors}"

# Default set of tenors to pull -- enough to cover a bond out to 10Y with a
# handful of points in between for the interpolation to work with.
DEFAULT_TENORS = ["3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y"]


def _tenor_to_years(tenor: str) -> float:
    """'3M' -> 0.25, '1Y' -> 1.0, etc."""
    unit = tenor[-1]
    amount = int(tenor[:-1])
    if unit == "M":
        return amount / 12.0
    if unit == "Y":
        return float(amount)
    raise ValueError(f"Unrecognised tenor code: {tenor!r}")


def fetch_ecb_spot_curve(tenors: list = None) -> DiscountCurve:
    """Fetch the latest published euro area AAA spot-rate curve from ECB
    SDW and return it as a DiscountCurve. This function is explicitly
    "live" -- it hits the network every time it's called and will raise
    if that network call fails, rather than silently falling back to
    something else, since a silent fallback would be far more confusing
    than an obvious error.
    """
    tenors = tenors or DEFAULT_TENORS
    series_keys = "+".join(f"SR_{t}" for t in tenors)
    url = SDW_BASE_URL.format(tenors=series_keys) + "?format=csvdata&lastNObservations=1"

    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            payload = response.read().decode("utf-8")
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach ECB SDW at {url}: {exc}") from exc

    rates_by_tenor = {}
    reader = csv.DictReader(io.StringIO(payload))
    for row in reader:
        tenor_code = row["DATA_TYPE_FM"].removeprefix("SR_")
        rates_by_tenor[tenor_code] = float(row["OBS_VALUE"]) / 100.0  # percent -> decimal

    missing = [t for t in tenors if t not in rates_by_tenor]
    if missing:
        raise RuntimeError(f"ECB SDW response was missing tenor(s): {missing}")

    pairs = sorted((_tenor_to_years(t), rates_by_tenor[t]) for t in tenors)
    times = [t for t, _ in pairs]
    zero_rates = [r for _, r in pairs]
    return DiscountCurve(times, zero_rates)
