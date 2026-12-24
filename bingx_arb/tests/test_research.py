import numpy as np
import pandas as pd

from pairsbot.config import PairConfig
from pairsbot.research import add_zscore, fit_model


def test_fit_model_recovers_hedge_ratio_and_cointegration():
    rng = np.random.default_rng(7)
    periods = 300
    log_b = np.linspace(4.0, 4.8, periods) + rng.normal(0, 0.02, periods)
    noise = np.zeros(periods)
    for index in range(1, periods):
        noise[index] = 0.4 * noise[index - 1] + rng.normal(0, 0.01)
    log_a = 0.3 + 1.4 * log_b + noise
    frame = pd.DataFrame(
        {"A": np.exp(log_a), "B": np.exp(log_b)},
        index=pd.date_range("2024-01-01", periods=periods, freq="15min", tz="UTC"),
    )
    config = PairConfig(lookback=100)
    model = fit_model(frame, config)
    assert abs(model.beta - 1.4) < 0.1
    assert model.coint_pvalue < 0.05
    data = add_zscore(frame, model)
    assert np.isfinite(data["z"]).all()
