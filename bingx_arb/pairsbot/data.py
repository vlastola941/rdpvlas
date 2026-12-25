import pandas as pd


def load_price_series(path: str) -> pd.Series:
    frame = pd.read_csv(path)
    if "timestamp" not in frame.columns and "time" in frame.columns:
        frame = frame.rename(columns={"time": "timestamp"})
    if not {"timestamp", "close"}.issubset(frame.columns):
        raise ValueError("CSV must contain timestamp/time and close")
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    frame = frame.set_index("timestamp").sort_index()
    frame = frame[~frame.index.duplicated(keep="last")]
    series = frame["close"].astype(float)
    if (series <= 0).any():
        raise ValueError("prices must be positive")
    return series


def align_pair(series_a: pd.Series, series_b: pd.Series) -> pd.DataFrame:
    frame = pd.concat([series_a.rename("A"), series_b.rename("B")], axis=1, join="inner")
    frame = frame.dropna().sort_index()
    if frame.empty:
        raise ValueError("aligned pair is empty")
    return frame
