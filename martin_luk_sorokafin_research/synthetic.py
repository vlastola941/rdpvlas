from __future__ import annotations

import numpy as np
import pandas as pd


def synthetic_frame(periods: int = 600, seed: int = 0) -> pd.DataFrame:
    if periods < 60:
        raise ValueError("synthetic smoke frame needs at least 60 bars")
    rng = np.random.default_rng(seed)
    positions = np.arange(periods, dtype=float)
    returns = rng.normal(0, 1.2, periods) + np.sin(positions / 5) * 1.5
    close = 100 + np.cumsum(returns)
    open_ = np.concatenate([[close[0]], close[:-1]]) + rng.normal(0, 0.3, periods)
    high = np.maximum(open_, close) + rng.uniform(0.5, 3.0, periods)
    low = np.minimum(open_, close) - rng.uniform(0.5, 3.0, periods)
    volume = rng.uniform(50, 200, periods)
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=pd.date_range("2024-01-01", periods=periods, freq="1h", tz="UTC"),
    )
