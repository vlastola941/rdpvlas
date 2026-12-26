import pandas as pd

from sorokafin.data import load_ohlcv_csv, normalize_ohlcv


def test_normalize_ohlcv_groups_bars_and_removes_current_bar(tmp_path):
    now = pd.Timestamp.now(tz="UTC").floor("15min")
    index = pd.to_datetime([now - pd.Timedelta(minutes=30), now - pd.Timedelta(minutes=15), now - pd.Timedelta(minutes=15), now], utc=True)
    frame = pd.DataFrame(
        {
            "open": [1.0, 2.0, 3.0, 4.0],
            "high": [2.0, 4.0, 3.5, 5.0],
            "low": [0.5, 1.5, 2.5, 3.5],
            "close": [1.5, 3.0, 3.2, 4.5],
            "volume": [1.0, 2.0, 3.0, 4.0],
        },
        index=index,
    )
    result = normalize_ohlcv(frame, "M15")
    assert len(result) == 2
    assert result.iloc[1]["open"] == 2.0
    assert result.iloc[1]["high"] == 4.0
    assert result.iloc[1]["low"] == 1.5
    assert result.iloc[1]["close"] == 3.2
    assert result.iloc[1]["volume"] == 5.0


def test_h4_resamples_closed_h1_bars():
    index = pd.date_range("2024-01-01", periods=8, freq="1h", tz="UTC")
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
    result = normalize_ohlcv(frame, "H4")
    assert len(result) == 2
    first = result.iloc[0]
    assert first["open"] == 1.0
    assert first["high"] == 5.0
    assert first["low"] == 0.5
    assert first["close"] == 4.5
    assert first["volume"] == 4.0
    assert result.index[0] == pd.Timestamp("2024-01-01T00:00:00Z")
    assert result.index[1] == pd.Timestamp("2024-01-01T04:00:00Z")


def test_csv_loader_accepts_timestamp_column(tmp_path):
    path = tmp_path / "bars.csv"
    pd.DataFrame(
        {
            "timestamp": ["2024-01-01T00:00:00Z", "2024-01-01T01:00:00Z"],
            "open": [1.0, 2.0],
            "high": [2.0, 3.0],
            "low": [0.5, 1.5],
            "close": [1.5, 2.5],
        }
    ).to_csv(path, index=False)
    result = load_ohlcv_csv(path, "H1")
    assert len(result) == 2
    assert result.index.tz is not None
