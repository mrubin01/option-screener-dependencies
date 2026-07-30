# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project purpose

This project generates dependency data files consumed by the separate `option_screener_oop`
project. It uses `yfinance` to enrich raw ticker lists with sector, industry, and beta data,
then filters stocks down to a set matching specific criteria.

The project is in early bootstrap stage — `main.py` currently only ingests the raw ticker
universe; sector/industry/beta enrichment and filtering are not yet implemented.

## Environment

Use the dedicated conda environment `option_screener-dependencies` (not the system Python):

```bash
conda activate option_screener-dependencies
python main.py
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
