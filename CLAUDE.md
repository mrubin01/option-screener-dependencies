# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project purpose

This project generates dependency data files consumed by the separate `option_screener_oop`
project. It uses `yfinance` to enrich raw ticker lists with sector, industry, and beta data,
then filters stocks down to a set matching specific criteria.

`main.py` implements the full pipeline: for each exchange it reads the raw ticker list,
filters to equities/ETFs under a price threshold (NASDAQ/NYSE $100, ARCA $200) with an
option expiring in the next 30 days, excludes the Healthcare sector, and writes the matches
(ticker, sector, industry, beta, ex-dividend date, earnings date) to a CSV. Ex-dividend and
earnings dates that have already passed are omitted (written as an empty field) rather than
shown as stale past dates.

Healthcare is excluded because that sector is prone to extreme binary event risk around FDA
approval/rejection decisions (-50% to -80% moves in days), which breaks the risk assumptions
options strategies rely on. The sector check runs right after the price filter, before the
`.options`/`.calendar` API calls, so excluded tickers also skip those calls.

Progress per exchange is tracked in `.progress_{exchange}.txt`, whose first line stamps the
date of the run it belongs to. Reruns on the same day resume from where they left off
(already-processed tickers aren't rechecked). Once that stamped date is no longer today, the
progress file and its CSV are treated as stale and the exchange starts over from scratch —
each calendar day gets a full rescan, since price/beta/dividend/earnings data changes daily.

## Environment

Use the dedicated conda environment `option_screener-dependencies` (not the system Python):

```bash
conda activate option_screener-dependencies
python main.py               # full run across all 3 exchanges
python main.py --limit 100   # cap tickers scanned per exchange, for testing
```

## Input data

Raw ticker lists are read from `~/shared_data/` (outside this repo, shared with other
projects on the machine):

- `nasdaq_tickers_last.txt`
- `nyse_tickers_last.txt`
- `arca_tickers_last.txt`

Format: one ticker per line, CRLF line endings, no trailing newline on the last line, no
header row. Tickers may include special characters (e.g. `ABR^D` for preferred shares).
Always read these with `.strip()` per line rather than assuming a fixed line ending.

These files are refreshed externally (outside this repo) — treat them as read-only input.
