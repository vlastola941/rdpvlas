# Research data

Place local CSV inputs here. Do not commit real account data, API keys, or `.env` files.

For backtesting, each row should describe one settled match and include:

- `sport`, `home`, `away`, `commence_time`
- decimal `odds` for available markets, including separate `odds_dnb_home` and `odds_dnb_away` fields for DNB
- `lines` for totals/spreads
- model `probabilities` for every offered outcome, including explicit push probabilities for integer totals/spreads
- final `home_score` and `away_score`

Example columns are implemented in `betbot/pipeline.py`; keep probability sets internally consistent (`p_win + p_loss + p_push = 1` for push markets).

The Odds API can supply market odds for research scans, but it does not by itself provide a validated predictive probability model or settled results.
