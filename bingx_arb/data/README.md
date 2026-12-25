# Data

Place one CSV per leg with columns `timestamp,open,high,low,close,volume` for walk-forward validation, or `timestamp,close`/`time,close` for the original research loader. Timestamps must be UTC and aligned by the loaders through an inner join.

`BingxPublicClient` caches public OHLCV and funding history in an external directory. Market data and credentials are not committed to the repository. Liquidity eligibility for pair selection is recomputed from screen-window M15 data rather than current ticker volume.
