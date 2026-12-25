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
