"""Real bond lookup: fetch an actual traded bond's terms and price by ISIN.

Source: Deutsche Börse's live market data site (live.deutsche-boerse.com,
the modern home of what used to be boerse-frankfurt.de's bond pages).
Personal, non-commercial use is covered by their published Disclaimer's
license grant (it only restricts *commercializing* the data -- reselling
it or building a paid service on top of it -- not fetching it for your
own analysis). No API key, no login.

Why Playwright instead of a plain HTTP request: the page is mostly
server-rendered (a plain GET already returns price fields like last price
and previous close, embedded as JSON), but the coupon, maturity, and
interest-schedule fields are only filled in by JavaScript running in a
real browser after the initial page load. A plain HTTP client never sees
them -- only something that actually executes the page's JavaScript does,
which is what Playwright's headless Chromium does here.

Why this file runs Playwright in a SUBPROCESS rather than calling it
directly: Playwright's sync API only works on a real main thread. That's
fine from a plain script (examples/real_bond_signal.py runs on the main
thread of its own process), but Streamlit executes app.py's script body
on a worker thread it manages internally -- calling sync_playwright()
straight from there hangs rather than raising a clean error. Spawning a
short-lived child process sidesteps this entirely: the child always gets
its own genuine main thread, regardless of what thread the caller is on.
"""
import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path

_FREQUENCY_TEXT_MAP = {
    "yearly": 1,
    "annually": 1,
    "half-yearly": 2,
    "semi-annually": 2,
    "semi-annual": 2,
    "quarterly": 4,
    "monthly": 12,
}

_chromium_ready = False


def _ensure_chromium_installed() -> None:
    """Playwright needs its browser binary downloaded separately from the
    `pip install`. On a normal dev machine you'd run `playwright install
    chromium` once by hand -- but a freshly-deployed Streamlit host (e.g.
    Streamlit Community Cloud) only runs `pip install -r requirements.txt`,
    with no equivalent post-install hook. So: check once per process, and
    install on the spot if it's missing, rather than assuming it's there.
    """
    global _chromium_ready
    if _chromium_ready:
        return
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            browser.close()
        _chromium_ready = True
    except Exception:
        subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
        _chromium_ready = True


def _parse_ddmmyyyy(text: str) -> date:
    day, month, year = text.strip().split("/")
    return date(int(year), int(month), int(day))


def _parse_percent(text: str) -> float:
    return float(text.strip().rstrip("%")) / 100.0


def _parse_number(text: str) -> float:
    return float(text.strip().replace(",", ""))


@dataclass
class RealBondQuote:
    isin: str
    name: str
    issuer: str
    currency: str
    face: float
    coupon_rate: float
    issue_date: date
    maturity_date: date
    frequency: int
    last_price: float
    closing_price_prev_day: float
    as_of: str


def _fetch_bond_by_isin_impl(isin: str) -> RealBondQuote:
    """The actual Playwright fetch. Must run on a main thread -- called
    only from the `--fetch-isin` subprocess entry point below, never
    directly by application code (use `fetch_bond_by_isin` for that)."""
    _ensure_chromium_installed()
    from playwright.sync_api import sync_playwright

    isin = isin.strip().upper()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        response = page.goto(f"https://live.deutsche-boerse.com/bond/{isin}", wait_until="networkidle")

        if response is None or response.status >= 400:
            browser.close()
            raise ValueError(f"No bond found for ISIN {isin!r} on Deutsche Boerse")

        # Each widget on the page (price, interest rates, master data)
        # hydrates independently and at a slightly different time -- wait
        # for every field we actually need, not just one, otherwise a
        # widget that hasn't finished loading yet reads as an empty or
        # placeholder ("-") value and produces a flaky parse failure.
        required_labels = ["Coupon", "Maturity", "Last price", "Closing price prev trading day"]
        try:
            page.wait_for_function(
                """(labels) => {
                    const cells = Array.from(document.querySelectorAll('td.widget-table-cell'));
                    return labels.every(wanted => {
                        const label = cells.find(td => td.textContent.trim() === wanted);
                        if (!label) return false;
                        const value = label.nextElementSibling;
                        const text = value ? value.textContent.trim() : '';
                        return text.length > 0 && text !== '-';
                    });
                }""",
                arg=required_labels,
                timeout=20000,
            )
        except Exception as exc:
            browser.close()
            raise ValueError(f"ISIN {isin!r}: not all bond fields loaded in time") from exc

        name = page.title().split(" Bond |")[0].strip()

        rows = page.eval_on_selector_all(
            "table.widget-table tr",
            """trs => trs.map(tr => {
                const tds = tr.querySelectorAll('td');
                return tds.length >= 2 ? [tds[0].textContent.trim(), tds[1].textContent.trim()] : null;
            }).filter(Boolean)""",
        )
        browser.close()

    fields = {label: value for label, value in rows if label}

    frequency_text = fields.get("Interest payment count", "").lower()
    if frequency_text not in _FREQUENCY_TEXT_MAP:
        raise ValueError(f"Unrecognised interest payment frequency: {frequency_text!r}")

    return RealBondQuote(
        isin=isin,
        name=name,
        issuer=fields.get("Issuer", ""),
        currency=fields.get("Issue currency", ""),
        face=100.0,  # these bonds are quoted/traded as a percent of a 100 nominal
        coupon_rate=_parse_percent(fields["Coupon"]),
        issue_date=_parse_ddmmyyyy(fields.get("Interest commencement date") or fields["Issue date"]),
        maturity_date=_parse_ddmmyyyy(fields["Maturity"]),
        frequency=_FREQUENCY_TEXT_MAP[frequency_text],
        last_price=_parse_number(fields["Last price"]),
        closing_price_prev_day=_parse_number(fields["Closing price prev trading day"]),
        as_of=datetime.now().isoformat(timespec="seconds"),
    )


def fetch_bond_by_isin(isin: str) -> RealBondQuote:
    """Fetch a real bond's terms and price from Deutsche Börse by ISIN.

    Safe to call from any thread (including Streamlit's) -- the actual
    browser work happens in a child process. Raises ValueError if the
    ISIN isn't a bond listed there, or if the fetch fails for any reason.
    """
    result = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--fetch-isin", isin],
        capture_output=True,
        text=True,
        timeout=90,
    )
    if result.returncode != 0:
        raise ValueError(result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "Fetch failed")

    payload = json.loads(result.stdout)
    payload["issue_date"] = date.fromisoformat(payload["issue_date"])
    payload["maturity_date"] = date.fromisoformat(payload["maturity_date"])
    return RealBondQuote(**payload)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--fetch-isin":
        try:
            quote = _fetch_bond_by_isin_impl(sys.argv[2])
            payload = asdict(quote)
            payload["issue_date"] = quote.issue_date.isoformat()
            payload["maturity_date"] = quote.maturity_date.isoformat()
            print(json.dumps(payload))
            sys.exit(0)
        except Exception as exc:
            print(str(exc), file=sys.stderr)
            sys.exit(1)
