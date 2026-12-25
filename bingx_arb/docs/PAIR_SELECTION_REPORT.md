# Pair selection report

Research only; no profitable outcome is guaranteed. Raw market data and credentials are not committed.

## Data and validation design

- Source: public BingX USDT-M tickers, M15 OHLCV and 8h funding-rate history via `ccxt`.
- Window: 2026-10-26T01:15:00+00:00 through 2026-12-25T01:00:00+00:00 (60 days).
- Screening/train: before 2026-12-05T01:15:00+00:00; holdout: sequential walk-forward folds after that timestamp.
- Execution: signal on a closed M15 bar, entry/exit at the next bar open; no future bars used for model fitting.
- Costs: taker fees and slippage on both legs; signed historical funding cash flows. Incomplete funding data blocks portfolio selection. The screen cost hurdle is `[4 × (fee + slippage) + 2 × daily funding × holding days] / 100` percent of one-leg notional.
- Strict filters: both legs >= 10M USDT average daily volume measured only on the screen window (M15 volume × close), correlation >= 0.80, Engle–Granger p <= 0.05, and spread movement above the round-trip cost hurdle. Current tickers are used only for symbol discovery.
- Max drawdown uses the marked equity curve, including open-position mark-to-market before closing costs.

## Candidate holdout results

| Pair | Sector | Screen p | Fold p range | Trades | Win rate % | Profit factor | Max DD % | Expectancy USDT / % | Net PnL USDT | Funding | Status |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---|---|
| BNB_ETH | L1 | 0.04499 | 0.045–0.694 | 9 | 22.22 | 0.89 | 0.20 | -0.25 / -0.04 | -2.23 | yes | NO_POSITIVE_OOS |
| ONDO_XRP | Cross-sector | 0.03879 | 0.0388–0.936 | 114 | 9.65 | 0.13 | 1.04 | -0.91 / -0.21 | -103.56 | no | FUNDING_INCOMPLETE |
| APT_FIL | Cross-sector | 0.04789 | 0.0479–0.963 | 132 | 12.88 | 0.20 | 1.02 | -0.73 / -0.19 | -96.98 | yes | NO_POSITIVE_OOS |
| APT_SUI | L1 | 0.03228 | 0.0323–0.721 | 50 | 26.00 | 0.41 | 0.44 | -0.67 / -0.15 | -33.40 | yes | NO_POSITIVE_OOS |
| ETH_XRP | Cross-sector | 0.002253 | 0.00225–0.578 | 78 | 16.67 | 0.22 | 0.53 | -0.63 / -0.17 | -48.93 | yes | NO_POSITIVE_OOS |
| SOL_WLD | Cross-sector | 0.02632 | 0.0235–0.559 | 55 | 16.36 | 0.42 | 0.51 | -0.61 / -0.13 | -33.78 | yes | NO_POSITIVE_OOS |
| APT_WIF | Cross-sector | 0.01989 | 0.0199–0.868 | 85 | 12.94 | 0.28 | 0.85 | -0.80 / -0.16 | -68.36 | no | FUNDING_INCOMPLETE |
| BTC_XRP | Cross-sector | 0.04748 | 0.0475–0.603 | 23 | 13.04 | 0.17 | 0.34 | -1.32 / -0.25 | -30.30 | yes | NO_POSITIVE_OOS |
| ETH_ONDO | Cross-sector | 0.006696 | 0.0067–0.713 | 21 | 33.33 | 0.58 | 0.16 | -0.48 / -0.11 | -10.12 | no | FUNDING_INCOMPLETE |
| ETH_FIL | Cross-sector | 0.01075 | 0.0108–0.803 | 39 | 17.95 | 0.31 | 0.32 | -0.82 / -0.20 | -32.07 | yes | NO_POSITIVE_OOS |
| AAVE_ENA | Cross-sector | 0.01513 | 0.0151–0.369 | 97 | 20.62 | 0.50 | 0.71 | -0.64 / -0.13 | -61.67 | no | FUNDING_INCOMPLETE |
| LINK_LTC | Cross-sector | 0.01199 | 0.012–0.758 | 72 | 13.89 | 0.32 | 0.69 | -0.67 / -0.15 | -48.28 | yes | NO_POSITIVE_OOS |
| FLOKI_SOL | Cross-sector | 0.03566 | 0.0357–0.872 | 49 | 8.16 | 0.22 | 0.55 | -0.88 / -0.19 | -43.33 | yes | NO_POSITIVE_OOS |
| AVAX_ONDO | Cross-sector | 0.02396 | 0.024–0.803 | 55 | 3.64 | 0.01 | 0.53 | -0.95 / -0.21 | -52.02 | no | FUNDING_INCOMPLETE |
| ETH_FLOKI | Cross-sector | 0.0115 | 0.0115–0.737 | 136 | 10.29 | 0.06 | 1.35 | -0.98 / -0.22 | -132.81 | yes | NO_POSITIVE_OOS |
| ETH_SOL | L1 | 0.0006405 | 0.00064–0.409 | 59 | 11.86 | 0.23 | 0.62 | -0.88 / -0.21 | -51.99 | yes | NO_POSITIVE_OOS |
| AVAX_LINK | Cross-sector | 0.4411 | - | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | - | SCREEN_REJECTED: correlation/cointegration filter |
| DOGE_PEPE | Meme | 0.2177 | - | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | - | SCREEN_REJECTED: correlation/cointegration filter |

## Portfolio decision

No pair met all validation criteria. No unvalidated pair should be added to `DEFAULT_PORTFOLIO`.

## Screening summary

- Evaluated pairs: 530; passed screen: 16; selected for validation: 16.
- Passed by sector: {'Cross-sector': 13, 'L1': 3}.
- Pairs passing the cointegration filter in every holdout fold: 0.
- AVAX_LINK and DOGE_PEPE were evaluated explicitly with their existing entry/exit settings; they did not bypass any filter.
- Regenerate with `python -m pairsbot.pair_selection --data-dir <external-cache> --days 60 --end 2026-12-25T01:00:00+00:00 --report docs/PAIR_SELECTION_REPORT.md`.

## Higher-timeframe comparative study

Research only; no profitable outcome is guaranteed. This section is appended to the strict M15 Taker baseline above.

### Design

- End-exclusive boundary: `2026-12-25T00:00:00+00:00`; study length: 120 days; screen/train: first 80 days; OOS: final 40 days.
- Common study start: `2026-08-27T00:00:00+00:00`. H1 last bar: `2026-12-24T23:00:00+00:00`; H4 last bar: `2026-12-24T20:00:00+00:00`; D1 last bar: `2026-12-24T00:00:00+00:00`.
- Public BingX USDT-M data via `ccxt`; raw OHLCV/funding caches stay outside the repository. Current tickers are used only for discovery; pair ranking uses historical screen-window H1 volume.
- Pair candidates: top liquid combinations plus BTC/ETH, SOL/ETH, AVAX/LINK, ADA/XRP, SUI/SOL, BNB/BTC and legacy DOGE/PEPE. Orientation is shown explicitly as A/B.
- Strict pair filters are unchanged: correlation >= 0.80, Engle–Granger p <= 0.05, entry_z >= 2.1, and the taker-cost coverage hurdle is retained for screening. H1/H4 Kalman models are fitted only on prior fold data. Screen-rejected pairs receive OOS diagnostics only and can never be selected.
- H1/H4 execution: next-bar limit orders referenced to the signal-bar close, both legs required for Maker pricing; one-sided fills are flattened at the execution-bar close with taker orders. Maker fee 2 bps, taker fee 5 bps, slippage 5 bps, signed historical funding. Bar timestamps label the execution bar.
- H4/D1 trend: closed-bar Donchian breakout with fixed a-priori parameters, next-open taker entry, ATR trailing stop, TP3R partial exit of one third and TP5R/full/time/exit stops. Partial lots are reported separately; no fold fitting is performed.
- Eligibility additionally requires at least five OOS lots, positive aggregate and each-fold net PnL, profit factor > 1, complete funding, all pair fold filters passed, and drawdown below the risk limit.

### Method comparison

| Study | Execution/model | Result |
|---|---|---|
| M15 static OLS baseline above | Taker; strict screen | 530 evaluated pairs; 0 positive OOS |
| H1/H4 Kalman | Maker/taker fallback; dynamic hedge | 50 pair-timeframe tests; 0 eligible |
| H4/D1 Donchian trend | Taker; ATR trail and partial TP | 44 asset-timeframe tests; 0 eligible |

### H1/H4 pair candidates

| Study | Pair (A/B) | Screen p | Fold p range | Trades | Win rate % | PF | Max DD % | Expectancy USDT / % | Net PnL USDT | Funding | Status |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---|---|
| 1h | BTC_SOL (BTC/USDT:USDT / SOL/USDT:USDT) | 0.619 | 0.11–0.718 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | BTC_SOL (BTC/USDT:USDT / SOL/USDT:USDT) | 0.631 | 0.0867–0.69 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | BTC_ZEC (BTC/USDT:USDT / ZEC/USDT:USDT) | 0.936 | 0.173–0.936 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | BTC_ZEC (BTC/USDT:USDT / ZEC/USDT:USDT) | 0.553 | 0.553–0.992 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | ETH_ZEC (ETH/USDT:USDT / ZEC/USDT:USDT) | 0.462 | 0.123–0.612 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | ETH_ZEC (ETH/USDT:USDT / ZEC/USDT:USDT) | 0.4 | 0.249–1 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | SOL_ZEC (SOL/USDT:USDT / ZEC/USDT:USDT) | 0.935 | 0.114–0.965 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | SOL_ZEC (SOL/USDT:USDT / ZEC/USDT:USDT) | 0.655 | 0.527–1 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | BTC_NEAR (BTC/USDT:USDT / NEAR/USDT:USDT) | 0.166 | 0.166–0.994 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | BTC_NEAR (BTC/USDT:USDT / NEAR/USDT:USDT) | 0.945 | 0.128–0.992 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | ETH_NEAR (ETH/USDT:USDT / NEAR/USDT:USDT) | 0.285 | 0.267–0.975 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | ETH_NEAR (ETH/USDT:USDT / NEAR/USDT:USDT) | 0.949 | 0.197–0.994 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | NEAR_SOL (NEAR/USDT:USDT / SOL/USDT:USDT) | 0.109 | 0.109–0.833 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | NEAR_SOL (NEAR/USDT:USDT / SOL/USDT:USDT) | 0.538 | 0.516–0.773 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | NEAR_ZEC (NEAR/USDT:USDT / ZEC/USDT:USDT) | 0.755 | 0.14–0.755 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | NEAR_ZEC (NEAR/USDT:USDT / ZEC/USDT:USDT) | 0.74 | 0.264–0.818 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | BTC_XRP (BTC/USDT:USDT / XRP/USDT:USDT) | 0.954 | 0.0518–0.954 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | BTC_XRP (BTC/USDT:USDT / XRP/USDT:USDT) | 0.827 | 0.00119–0.827 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | ETH_XRP (ETH/USDT:USDT / XRP/USDT:USDT) | 0.505 | 0.00537–0.505 | 3 | 33.33 | 0.45 | 0.18 | -2.67 / -0.89 | -8.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | ETH_XRP (ETH/USDT:USDT / XRP/USDT:USDT) | 0.6 | 0.000653–0.6 | 1 | 100.00 | inf | 0.06 | 0.91 / 0.20 | 0.91 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | SOL_XRP (SOL/USDT:USDT / XRP/USDT:USDT) | 0.902 | 0.0107–0.902 | 6 | 50.00 | 0.64 | 0.11 | -0.42 / -0.08 | -2.54 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | SOL_XRP (SOL/USDT:USDT / XRP/USDT:USDT) | 0.589 | 0.146–0.589 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | XRP_ZEC (XRP/USDT:USDT / ZEC/USDT:USDT) | 0.333 | 0.00288–0.85 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | XRP_ZEC (XRP/USDT:USDT / ZEC/USDT:USDT) | 0.596 | 0.0282–1 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | NEAR_XRP (NEAR/USDT:USDT / XRP/USDT:USDT) | 0.384 | 0.000621–0.981 | 4 | 25.00 | 0.13 | 0.61 | -9.36 / -1.59 | -37.43 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | NEAR_XRP (NEAR/USDT:USDT / XRP/USDT:USDT) | 0.557 | 0.26–0.855 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | AAVE_BTC (AAVE/USDT:USDT / BTC/USDT:USDT) | 0.238 | 0.183–0.422 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | AAVE_BTC (AAVE/USDT:USDT / BTC/USDT:USDT) | 0.274 | 0.274–0.745 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | AAVE_ETH (AAVE/USDT:USDT / ETH/USDT:USDT) | 0.438 | 0.105–0.61 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | AAVE_ETH (AAVE/USDT:USDT / ETH/USDT:USDT) | 0.282 | 0.153–0.578 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | AAVE_SOL (AAVE/USDT:USDT / SOL/USDT:USDT) | 0.403 | 0.403–0.916 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | AAVE_SOL (AAVE/USDT:USDT / SOL/USDT:USDT) | 0.581 | 0.575–0.775 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | AAVE_ZEC (AAVE/USDT:USDT / ZEC/USDT:USDT) | 0.888 | 0.0129–0.963 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | AAVE_ZEC (AAVE/USDT:USDT / ZEC/USDT:USDT) | 0.276 | 0.127–1 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | AAVE_NEAR (AAVE/USDT:USDT / NEAR/USDT:USDT) | 0.435 | 0.288–0.994 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | AAVE_NEAR (AAVE/USDT:USDT / NEAR/USDT:USDT) | 0.978 | 0.177–1 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | BTC_ETH (BTC/USDT:USDT / ETH/USDT:USDT) | 0.951 | 0.00204–0.951 | 1 | 0.00 | 0.00 | 0.08 | -4.60 / -0.95 | -4.60 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | BTC_ETH (BTC/USDT:USDT / ETH/USDT:USDT) | 0.616 | 0.00272–0.616 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | SOL_ETH (SOL/USDT:USDT / ETH/USDT:USDT) | 0.511 | 0.211–0.798 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | SOL_ETH (SOL/USDT:USDT / ETH/USDT:USDT) | 0.62 | 0.389–0.731 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | AVAX_LINK (AVAX/USDT:USDT / LINK/USDT:USDT) | 0.814 | 0.369–0.933 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | AVAX_LINK (AVAX/USDT:USDT / LINK/USDT:USDT) | 0.225 | 0.225–0.869 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | ADA_XRP (ADA/USDT:USDT / XRP/USDT:USDT) | 0.74 | 0.119–0.898 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | ADA_XRP (ADA/USDT:USDT / XRP/USDT:USDT) | 0.43 | 0.0418–0.567 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | SUI_SOL (SUI/USDT:USDT / SOL/USDT:USDT) | 0.28 | 0.254–0.725 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | SUI_SOL (SUI/USDT:USDT / SOL/USDT:USDT) | 0.0313 | 0.0313–0.875 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | INSUFFICIENT_TRADES |
| 1h | BNB_BTC (BNB/USDT:USDT / BTC/USDT:USDT) | 0.229 | 0.229–0.875 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | BNB_BTC (BNB/USDT:USDT / BTC/USDT:USDT) | 0.464 | 0.00124–0.69 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 1h | DOGE_PEPE (1000PEPE/USDT:USDT / DOGE/USDT:USDT) | 0.679 | 0.0395–0.679 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |
| 4h | DOGE_PEPE (1000PEPE/USDT:USDT / DOGE/USDT:USDT) | 0.357 | 0.00936–0.571 | 0 | 0.00 | 0.00 | 0.00 | 0.00 / 0.00 | 0.00 | yes | SCREEN_REJECTED: correlation/cointegration filter; OOS_DIAGNOSTIC |

### H4/D1 directional candidates

| Symbol | TF | Trades | Win rate % | PF | Max DD % | Expectancy USDT / % | Net PnL USDT | Funding | Status |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| BTC/USDT:USDT | 4h | 14 | 35.71 | 0.68 | 0.66 | -1.67 / -0.13 | -23.32 | yes | NO_POSITIVE_OOS |
| BTC/USDT:USDT | 1d | 2 | 100.00 | inf | 0.12 | 30.77 / 25.13 | 61.53 | yes | INSUFFICIENT_TRADES |
| ETH/USDT:USDT | 4h | 11 | 18.18 | 0.08 | 0.87 | -6.77 / -2.71 | -74.50 | yes | NO_POSITIVE_OOS |
| ETH/USDT:USDT | 1d | 1 | 100.00 | inf | 0.17 | 27.89 / 11.15 | 27.89 | yes | INSUFFICIENT_TRADES |
| SOL/USDT:USDT | 4h | 9 | 33.33 | 0.30 | 0.45 | -3.27 / -1.31 | -29.46 | yes | NO_POSITIVE_OOS |
| SOL/USDT:USDT | 1d | 1 | 0.00 | 0.00 | 0.25 | -21.07 / -8.43 | -21.07 | yes | INSUFFICIENT_TRADES |
| ZEC/USDT:USDT | 4h | 11 | 45.45 | 0.55 | 1.10 | -5.41 / 0.20 | -59.48 | yes | NO_POSITIVE_OOS |
| ZEC/USDT:USDT | 1d | 2 | 0.00 | 0.00 | 1.12 | -43.43 / -17.37 | -86.86 | yes | INSUFFICIENT_TRADES |
| NEAR/USDT:USDT | 4h | 11 | 27.27 | 0.74 | 0.59 | -1.86 / -0.74 | -20.48 | yes | NO_POSITIVE_OOS |
| NEAR/USDT:USDT | 1d | 2 | 50.00 | 0.41 | 0.59 | -16.42 / -6.57 | -32.84 | yes | INSUFFICIENT_TRADES |
| XRP/USDT:USDT | 4h | 17 | 17.65 | 0.24 | 0.82 | -4.60 / -1.16 | -78.19 | yes | NO_POSITIVE_OOS |
| XRP/USDT:USDT | 1d | 1 | 100.00 | inf | 0.24 | 9.96 / 3.98 | 9.96 | yes | INSUFFICIENT_TRADES |
| AAVE/USDT:USDT | 4h | 12 | 8.33 | 0.14 | 0.92 | -6.41 / -2.56 | -76.88 | yes | NO_POSITIVE_OOS |
| AAVE/USDT:USDT | 1d | 1 | 0.00 | 0.00 | 0.29 | -26.50 / -10.60 | -26.50 | yes | INSUFFICIENT_TRADES |
| HYPE/USDT:USDT | 4h | 10 | 10.00 | 0.16 | 1.18 | -9.11 / -3.64 | -91.05 | yes | NO_POSITIVE_OOS |
| HYPE/USDT:USDT | 1d | 1 | 100.00 | inf | 0.01 | 6.03 / 2.41 | 6.03 | yes | INSUFFICIENT_TRADES |
| UNI/USDT:USDT | 4h | 10 | 30.00 | 0.86 | 0.55 | -0.88 / -0.35 | -8.85 | yes | NO_POSITIVE_OOS |
| UNI/USDT:USDT | 1d | 1 | 100.00 | inf | 0.21 | 39.90 / 15.96 | 39.90 | yes | INSUFFICIENT_TRADES |
| AVAX/USDT:USDT | 4h | 13 | 15.38 | 0.04 | 0.83 | -5.35 / -2.14 | -69.49 | yes | NO_POSITIVE_OOS |
| AVAX/USDT:USDT | 1d | 1 | 100.00 | inf | 0.16 | 31.54 / 12.62 | 31.54 | yes | INSUFFICIENT_TRADES |
| 1000PEPE/USDT:USDT | 4h | 11 | 27.27 | 0.25 | 0.95 | -6.08 / -2.43 | -66.92 | yes | NO_POSITIVE_OOS |
| 1000PEPE/USDT:USDT | 1d | 2 | 0.00 | 0.00 | 0.57 | -3.60 / -1.44 | -7.21 | yes | INSUFFICIENT_TRADES |
| BNB/USDT:USDT | 4h | 10 | 40.00 | 1.18 | 0.32 | 0.61 / 0.85 | 6.12 | yes | NO_POSITIVE_OOS |
| BNB/USDT:USDT | 1d | 1 | 100.00 | inf | 0.15 | 38.29 / 15.32 | 38.29 | yes | INSUFFICIENT_TRADES |
| SUI/USDT:USDT | 4h | 12 | 33.33 | 0.34 | 0.84 | -4.71 / -1.13 | -56.46 | yes | NO_POSITIVE_OOS |
| SUI/USDT:USDT | 1d | 1 | 100.00 | inf | 0.17 | 28.64 / 11.46 | 28.64 | yes | INSUFFICIENT_TRADES |
| INJ/USDT:USDT | 4h | 11 | 18.18 | 0.08 | 1.55 | -11.97 / -4.79 | -131.69 | yes | NO_POSITIVE_OOS |
| INJ/USDT:USDT | 1d | 1 | 100.00 | inf | 0.19 | 55.82 / 22.33 | 55.82 | yes | INSUFFICIENT_TRADES |
| ENA/USDT:USDT | 4h | 12 | 25.00 | 0.53 | 1.06 | -4.26 / -0.36 | -51.11 | yes | NO_POSITIVE_OOS |
| ENA/USDT:USDT | 1d | 2 | 50.00 | 1.05 | 0.59 | 0.31 / 0.12 | 0.62 | yes | INSUFFICIENT_TRADES |
| TAO/USDT:USDT | 4h | 10 | 20.00 | 0.32 | 0.53 | -4.54 / -1.82 | -45.39 | yes | NO_POSITIVE_OOS |
| TAO/USDT:USDT | 1d | 1 | 0.00 | 0.00 | 0.28 | -27.67 / -11.07 | -27.67 | yes | INSUFFICIENT_TRADES |
| DOGE/USDT:USDT | 4h | 11 | 18.18 | 0.33 | 0.43 | -3.17 / -1.27 | -34.82 | yes | NO_POSITIVE_OOS |
| DOGE/USDT:USDT | 1d | 2 | 0.00 | 0.00 | 0.34 | -16.90 / -6.76 | -33.80 | yes | INSUFFICIENT_TRADES |
| WLD/USDT:USDT | 4h | 9 | 22.22 | 0.44 | 0.74 | -4.04 / -0.16 | -36.39 | yes | NO_POSITIVE_OOS |
| WLD/USDT:USDT | 1d | 2 | 50.00 | 26.84 | 0.38 | 13.01 / 5.21 | 26.03 | yes | INSUFFICIENT_TRADES |
| ARB/USDT:USDT | 4h | 12 | 16.67 | 0.25 | 1.27 | -7.53 / -2.01 | -90.31 | yes | NO_POSITIVE_OOS |
| ARB/USDT:USDT | 1d | 1 | 100.00 | inf | 0.20 | 5.63 / 2.25 | 5.63 | yes | INSUFFICIENT_TRADES |
| LTC/USDT:USDT | 4h | 11 | 54.55 | 2.44 | 0.23 | 3.52 / 3.56 | 38.69 | yes | NO_POSITIVE_OOS |
| LTC/USDT:USDT | 1d | 2 | 0.00 | 0.00 | 0.35 | -9.98 / -3.99 | -19.95 | yes | INSUFFICIENT_TRADES |
| ADA/USDT:USDT | 4h | 12 | 16.67 | 0.18 | 0.90 | -5.97 / -2.39 | -71.62 | yes | NO_POSITIVE_OOS |
| ADA/USDT:USDT | 1d | 1 | 0.00 | 0.00 | 0.19 | -11.76 / -4.71 | -11.76 | yes | INSUFFICIENT_TRADES |
| LINK/USDT:USDT | 4h | 9 | 33.33 | 0.46 | 0.31 | -2.61 / -1.05 | -23.53 | yes | NO_POSITIVE_OOS |
| LINK/USDT:USDT | 1d | 2 | 50.00 | 0.16 | 0.22 | -9.22 / -3.69 | -18.44 | yes | INSUFFICIENT_TRADES |

### Portfolio decision

No pair met all positive OOS criteria. `DEFAULT_PORTFOLIO` remains empty; the empty-portfolio live guard is intentional.
No directional module met all positive OOS criteria; no live trend module was connected.
