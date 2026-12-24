from datetime import datetime, timezone

import pandas as pd
import requests

BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"
BINANCE_PRICE_URL = "https://api.binance.com/api/v3/ticker/price"


class BinanceData:
    def __init__(self, session: requests.Session | None = None, timeout: int = 15):
        self.session = session or requests.Session()
        self.timeout = timeout

    def get_klines(self, symbol: str = "PAXGUSDT", interval: str = "15m", limit: int = 200) -> pd.DataFrame:
        response = self.session.get(
            BINANCE_KLINES_URL,
            params={"symbol": symbol, "interval": interval, "limit": limit},
            timeout=self.timeout,
        )
        response.raise_for_status()
        columns = [
            "open_time",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "close_time",
            "quote_volume",
            "trades",
            "taker_base",
            "taker_quote",
            "ignore",
        ]
        frame = pd.DataFrame(response.json(), columns=columns)
        for column in ["open", "high", "low", "close", "volume"]:
            frame[column] = frame[column].astype(float)
        frame["time"] = pd.to_datetime(frame["open_time"], unit="ms", utc=True)
        return frame.set_index("time")[["open", "high", "low", "close", "volume"]].sort_index()

    def get_price(self, symbol: str = "PAXGUSDT") -> float:
        response = self.session.get(BINANCE_PRICE_URL, params={"symbol": symbol}, timeout=self.timeout)
        response.raise_for_status()
        return float(response.json()["price"])


def load_ohlcv(path: str) -> pd.DataFrame:
    frame = pd.read_csv(path)
    if "timestamp" not in frame.columns and "time" in frame.columns:
        frame = frame.rename(columns={"time": "timestamp"})
    required = {"timestamp", "open", "high", "low", "close", "volume"}
    if not required.issubset(frame.columns):
        raise ValueError(f"CSV must contain {sorted(required)}")
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    frame = frame.set_index("timestamp").sort_index()
    for column in ["open", "high", "low", "close", "volume"]:
        frame[column] = frame[column].astype(float)
    return frame[["open", "high", "low", "close", "volume"]]


def closed_candles(frame: pd.DataFrame, now=None, interval_minutes: int = 15) -> pd.DataFrame:
    result = frame.copy().sort_index()
    if result.index.tz is None:
        result.index = result.index.tz_localize("UTC")
    else:
        result.index = result.index.tz_convert("UTC")
    current_time = pd.Timestamp(now or datetime.now(timezone.utc))
    if current_time.tzinfo is None:
        current_time = current_time.tz_localize("UTC")
    else:
        current_time = current_time.tz_convert("UTC")
    close_times = result.index + pd.Timedelta(minutes=interval_minutes)
    return result[close_times <= current_time]
