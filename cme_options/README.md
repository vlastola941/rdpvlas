# CME Options Helper

Research-only utilities for displaying theoretical CME option levels in MetaTrader 5. The Python fetcher only reads public data and writes a CSV file; it does not place orders or manage positions.

## Files

- `cme_options_fetcher.py` — Python 3.10+ fetcher, standard library only, with optional `curl_cffi` support.
- `mt5/CME_Options_Helper.mq5` — MT5 chart indicator.
- `tests/test_cme_options_fetcher.py` — offline tests with mocked HTTP responses.

## MT5 installation

1. Open the MT5 data folder from **File → Open Data Folder**.
2. Copy `mt5/CME_Options_Helper.mq5` to `MQL5/Indicators/CME_Options_Helper.mq5`.
3. Compile it in MetaEditor and attach `CME Options Helper` to a chart.
4. Put the generated `cme_levels.csv` in `MQL5/Files/cme_levels.csv`, or change the fetcher output path accordingly.

The indicator reads the CSV every 15 seconds. It removes old objects when the file is missing, a row is absent, the source is not accepted, or the data is stale. `InpMaxDataAgeMinutes` defaults to 90 minutes. The CSV timestamp is UTC; if the MT5 server clock is not UTC, set `InpServerUtcOffsetHours` to the server offset from UTC.

## Running the fetcher

From the repository root:

```bash
python cme_options/cme_options_fetcher.py --once \
  --output "/path/to/MQL5/Files/cme_levels.csv"
```

Without `--once`, the fetcher updates every 1800 seconds by default. Use `--interval <seconds>` to change the interval. The output can also be selected with the `CME_OUT_FILE` environment variable. On Windows, use a quoted path and the appropriate Python launcher.

`--allow-stale-fallback` is an explicit opt-in for research with daily Frankfurter data or the configured fallback price. Without it, unavailable spot data produces `NO_DATA`/`ERROR` rows with blank levels; no synthetic strike grid is emitted. Even when stale fallback is enabled, the row is marked with its source and is not accepted by the MT5 indicator as a live CME or Yahoo ETF source.

## HTTP and Yahoo fallback

If `curl_cffi` is installed, requests use `curl_cffi.requests.get(..., impersonate="chrome124")`; otherwise the fetcher uses `urllib`. Install the optional dependency with `python -m pip install curl_cffi` when TLS fingerprinting is needed.

When a CME request returns HTTP 403, the fetcher automatically tries the public Yahoo Finance option-chain endpoint `https://query1.finance.yahoo.com/v7/finance/options/{ETF}` using `FXE` for EURUSD, `FXB` for GBPUSD, `FXC` for USDCAD, and `GLD` for XAUUSD. ETF strikes are converted with `strike × spot / etf_price`; the resulting levels are already in spot terms, including USDCAD, so they are not inverted a second time. Yahoo rows have a `YAHOO_ETF_*` source and are accepted by the MT5 indicator as theoretical proxy levels, not as CME contract levels. Other HTTP errors do not trigger this fallback.

## CSV format

The file is UTF-8, semicolon-delimited, and has exactly 10 columns:

```text
updated;symbol;cme_code;call_wall;put_wall;max_pain;call_oi;put_oi;bias;source
```

`updated` is UTC in `YYYY.MM.DD HH:MM:SS` format. `bias` describes only the relative open-interest totals (`CALL_OI_GT_PUT`, `PUT_OI_GT_CALL`, `OI_BALANCED`, or `NO_DATA`); it is not a buy/sell signal. For the reciprocal CME USDCAD path, call/put walls are converted to spot terms and `max_pain` is intentionally blank because a reciprocal spot max-pain price cannot be derived by inversion. Yahoo ETF fallback levels are scaled linearly into spot terms instead; their max pain is calculated after that scaling and remains a theoretical ETF-proxy value.

## Data limitations

The fetcher uses CME public web endpoints and Yahoo chart/option-chain data. Public endpoint paths, response schemas, product IDs, and availability can change; verify them against the current CME Product Slate before relying on the output. ETF options are a proxy for FX or gold options, can be delayed, and are not equivalent to CME contracts. Option expirations are selected per chain, and max pain is calculated separately for the selected expiration. No live parser integration test, MetaEditor compilation, real order execution, or production deployment is included or approved by this module.

## Offline verification

```bash
python -m pytest cme_options/tests -q
```

Tests use mocked responses and do not require network access. A successful pytest run is not a MetaEditor compilation or a live market-data validation.
