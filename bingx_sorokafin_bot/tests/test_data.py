from datetime import datetime, timezone

import pandas as pd

from bingx_sorokafin_bot.data import BingxPublicClient, precision_step, resample_closed


def test_bingx_precision_values_are_step_sizes():
    assert precision_step(0.0001, 0.001) == 0.0001
    assert precision_step(1.0, 0.001) == 1.0
    assert precision_step(3, 0.001) == 0.001


def test_resample_closed_bars_and_fixed_end():
    index = pd.date_range("2024-01-01", periods=8, freq="15min", tz="UTC")
    frame = pd.DataFrame(
        {
            "open": [float(value) for value in range(1, 9)],
            "high": [float(value) + 1 for value in range(1, 9)],
            "low": [float(value) - 0.5 for value in range(1, 9)],
            "close": [float(value) + 0.5 for value in range(1, 9)],
            "volume": [1.0] * 8,
        },
        index=index,
    )
    end = datetime(2024, 1, 1, 2, tzinfo=timezone.utc)
    hourly = resample_closed(frame, "H1", end)
    assert len(hourly) == 2
    assert hourly.iloc[0]["open"] == 1.0
    assert hourly.iloc[0]["high"] == 5.0
    assert hourly.iloc[0]["volume"] == 4.0
    assert resample_closed(frame, "H4", end).empty
    m15 = resample_closed(frame, "M15", datetime(2024, 1, 1, 1, tzinfo=timezone.utc))
    assert len(m15) == 4


class FakeExchange:
    def fetch_ohlcv(self, symbol, timeframe, since=None, limit=1000):
        start = pd.Timestamp("2024-01-01T00:00:00Z")
        rows = []
        for offset in (0, 15, 60):
            timestamp = start + pd.Timedelta(minutes=offset)
            rows.append([int(timestamp.timestamp() * 1000), 1.0, 2.0, 0.5, 1.5, 10.0])
        return rows


def test_public_downloader_filters_unclosed_and_future_bars(tmp_path):
    client = BingxPublicClient(FakeExchange())
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    end = datetime(2024, 1, 1, 1, tzinfo=timezone.utc)
    frame = client.fetch_ohlcv_15m("BTC/USDT:USDT", start, end, tmp_path)
    assert len(frame) == 2
    assert frame.index[-1] == pd.Timestamp("2024-01-01T00:15:00Z")
    assert (tmp_path / "BTC_USDT_USDT_15m.csv").exists()
