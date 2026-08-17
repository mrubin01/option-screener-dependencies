import argparse
import csv
import time
from collections import deque
from datetime import date, datetime, timedelta
from pathlib import Path

import yfinance as yf

SHARED_DATA_DIR = Path("~/shared_data").expanduser()
OUTPUT_DIR = SHARED_DATA_DIR / "stock_options"

OPTIONS_WINDOW_DAYS = 30
CALLS_PER_MINUTE = 55

EXCLUDED_SECTORS = {"Healthcare"}

# (ticker file, max price, output csv name)
EXCHANGES = [
    ("nasdaq", SHARED_DATA_DIR / "nasdaq_tickers_last.txt", 100.0, "stocks_with_options_nasdaq.csv"),
    ("nyse", SHARED_DATA_DIR / "nyse_tickers_last.txt", 100.0, "stocks_with_options_nyse.csv"),
    ("arca", SHARED_DATA_DIR / "arca_tickers_last.txt", 200.0, "stocks_with_options_arca.csv"),
]


class RateLimiter:
    """Blocks callers so no more than `max_calls` happen in any rolling `period_seconds` window."""

    def __init__(self, max_calls: int, period_seconds: float = 60.0):
        self.max_calls = max_calls
        self.period_seconds = period_seconds
        self.call_times: deque[float] = deque()

    def wait(self) -> None:
        now = time.monotonic()
        while self.call_times and now - self.call_times[0] > self.period_seconds:
            self.call_times.popleft()
        if len(self.call_times) >= self.max_calls:
            sleep_time = self.period_seconds - (now - self.call_times[0])
            if sleep_time > 0:
                time.sleep(sleep_time)
        self.call_times.append(time.monotonic())


def read_tickers(path: Path) -> list[str]:
    with path.open() as f:
        return [line.strip() for line in f if line.strip()]


def has_option_in_window(expirations: tuple[str, ...], window_days: int) -> bool:
    today = date.today()
    cutoff = today + timedelta(days=window_days)
    for expiration in expirations:
        expiration_date = datetime.strptime(expiration, "%Y-%m-%d").date()
        if today <= expiration_date <= cutoff:
            return True
    return False


def process_ticker(symbol: str, max_price: float, rate_limiter: RateLimiter) -> dict | None:
    yf_ticker = yf.Ticker(symbol.replace("/", "-"))

    rate_limiter.wait()
    try:
        info = yf_ticker.info
    except Exception as e:
        print(f"  {symbol}: failed to fetch info ({e})")
        return None

    price = info.get("currentPrice") or info.get("regularMarketPrice")
    if price is None or price >= max_price:
        return None

    sector = info.get("sector") or ""
    if sector in EXCLUDED_SECTORS:
        return None

    rate_limiter.wait()
    try:
        expirations = yf_ticker.options
    except Exception as e:
        print(f"  {symbol}: failed to fetch options ({e})")
        return None

    if not has_option_in_window(expirations, OPTIONS_WINDOW_DAYS):
        return None

    rate_limiter.wait()
    try:
        calendar = yf_ticker.calendar
    except Exception as e:
        print(f"  {symbol}: failed to fetch calendar ({e})")
        calendar = {}

    today = date.today()

    ex_dividend_date = calendar.get("Ex-Dividend Date")
    if ex_dividend_date and ex_dividend_date < today:
        ex_dividend_date = None

    earnings_dates = calendar.get("Earnings Date") or []
    earnings_date = earnings_dates[0] if earnings_dates else None
    if earnings_date and earnings_date < today:
        earnings_date = None

    return {
        "ticker": symbol,
        "sector": sector,
        "industry": info.get("industry") or "",
        "beta": info.get("beta") if info.get("beta") is not None else "",
        "ex_dividend_date": ex_dividend_date.isoformat() if ex_dividend_date else "",
        "earnings_date": earnings_date.isoformat() if earnings_date else "",
    }


def process_exchange(name: str, tickers: list[str], max_price: float, csv_name: str, rate_limiter: RateLimiter) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUTPUT_DIR / csv_name
    progress_path = OUTPUT_DIR / f".progress_{name}.txt"

    today_str = date.today().isoformat()
    progress_lines = progress_path.read_text().splitlines() if progress_path.exists() else []
    stale = not progress_lines or progress_lines[0] != f"# run_date: {today_str}"

    if stale:
        # Progress is from a previous day (or missing) - a daily scan should reflect
        # today's prices/beta/dates, not resume a run that finished long ago.
        processed: set[str] = set()
        progress_path.write_text(f"# run_date: {today_str}\n")
        csv_path.unlink(missing_ok=True)
    else:
        processed = set(progress_lines[1:])

    remaining = [t for t in tickers if t not in processed]

    write_header = not csv_path.exists()
    print(f"{name}: {len(remaining)}/{len(tickers)} tickers left to process")

    start_time = time.monotonic()
    with csv_path.open("a", newline="") as csv_f, progress_path.open("a") as progress_f:
        writer = csv.writer(csv_f)
        if write_header:
            writer.writerow(["ticker", "sector", "industry", "beta", "ex_dividend_date", "earnings_date"])

        for i, symbol in enumerate(remaining, start=1):
            result = process_ticker(symbol, max_price, rate_limiter)
            if result:
                writer.writerow([
                    result["ticker"],
                    result["sector"],
                    result["industry"],
                    result["beta"],
                    result["ex_dividend_date"],
                    result["earnings_date"],
                ])
                csv_f.flush()

            progress_f.write(symbol + "\n")
            progress_f.flush()

            if i % 100 == 0:
                print(f"{name}: processed {i}/{len(remaining)}")

    elapsed = time.monotonic() - start_time
    print(f"{name}: done in {elapsed:.1f}s ({len(remaining)} tickers processed)")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="Only scan the first N tickers per exchange")
    args = parser.parse_args()

    rate_limiter = RateLimiter(max_calls=CALLS_PER_MINUTE)

    for name, tickers_path, max_price, csv_name in EXCHANGES:
        tickers = read_tickers(tickers_path)
        if args.limit is not None:
            tickers = tickers[: args.limit]
        process_exchange(name, tickers, max_price, csv_name, rate_limiter)

    print("Copy the new files from ~shared_data/stock_options/ into ~options-saas-refactored-phase1/scanner/metadata/")
    print("Commit these files into github to update docker and the staging/prod envs")


if __name__ == "__main__":
    main()
