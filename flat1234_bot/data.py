from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import time

import pandas as pd

from .config import InstrumentSpec


COIN_SYMBOLS = {
    "BTC": "BTC/USDT:USDT",
    "ETH": "ETH/USDT:USDT",
    "SOL": "SOL/USDT:USDT",
    "XRP": "XRP/USDT:USDT",
    "BNB": "BNB/USDT:USDT",
    "DOGE": "DOGE/USDT:USDT",
    "SUI": "SUI/USDT:USDT",
    "AVAX": "AVAX/USDT:USDT",
    "LINK": "LINK/USDT:USDT",
    "ADA": "ADA/USDT:USDT",
    "NEAR": "NEAR/USDT:USDT",
    "APT": "APT/USDT:USDT",
    "ARB": "ARB/USDT:USDT",
    "OP": "OP/USDT:USDT",
    "WIF": "WIF/USDT:USDT",
    "PEPE": "1000PEPE/USDT:USDT",
}
TIMEFRAME_MINUTES = {"M15": 15, "H1": 60, "H4": 240}
STUDY_TIMEFRAMES = ("H1", "H4")
DEFAULT_START = datetime(2026, 9, 26, tzinfo=timezone.utc)
DEFAULT_END = datetime(2026, 12, 25, tzinfo=timezone.utc)
DEFAULT_CACHE_DIR = Path("/tmp/bingx_sorokafin_data")


@dataclass(frozen=True)
class CoinRecord:
    coin: str
    symbol: str | None
    quote_volume_usdt: float
    eligible: bool
    spec: InstrumentSpec | None = None
    error: str | None = None


def safe_symbol(symbol: str) -> str:
    return symbol.replace("/", "_").replace(":", "_").replace("*", "_")


def precision_step(value, default: float) -> float:
    if isinstance(value, bool) or value is None:
        return default
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return default
    if numeric <= 0:
        return default
    if isinstance(value, float) or numeric < 1:
        return numeric
    if isinstance(value, int) and numeric <= 8:
        return 10 ** (-int(numeric))
    return numeric


def empty_ohlcv() -> pd.DataFrame:
    return pd.DataFrame(
        columns=["open", "high", "low", "close", "volume"],
        index=pd.DatetimeIndex([], tz="UTC", name="timestamp"),
    )


def _read_ohlcv_cache(path: Path) -> pd.DataFrame:
    if not path.exists():
        return empty_ohlcv()
    frame = pd.read_csv(path)
    if frame.empty:
        return empty_ohlcv()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    frame = frame.drop_duplicates("timestamp", keep="last").sort_values("timestamp").set_index("timestamp")
    for column in ("open", "high", "low", "close", "volume"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame.dropna(subset=["open", "high", "low", "close"])


def _write_ohlcv_cache(path: Path, frame: pd.DataFrame):
    path.parent.mkdir(parents=True, exist_ok=True)
    output = frame.rename_axis("timestamp").reset_index()
    output["timestamp"] = output["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    output.to_csv(path, index=False)


def _read_funding_cache(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=["rate"], index=pd.DatetimeIndex([], tz="UTC", name="timestamp"))
    frame = pd.read_csv(path)
    if frame.empty:
        return pd.DataFrame(columns=["rate"], index=pd.DatetimeIndex([], tz="UTC", name="timestamp"))
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    frame["rate"] = pd.to_numeric(frame["rate"], errors="coerce")
    return frame.dropna(subset=["rate"]).drop_duplicates("timestamp", keep="last").sort_values("timestamp").set_index("timestamp")


def _write_funding_cache(path: Path, frame: pd.DataFrame):
    path.parent.mkdir(parents=True, exist_ok=True)
    output = frame.rename_axis("timestamp").reset_index()
    if not output.empty:
        output["timestamp"] = output["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    output.to_csv(path, index=False)


def resample_closed(frame: pd.DataFrame, timeframe: str, end: datetime) -> pd.DataFrame:
    if timeframe not in TIMEFRAME_MINUTES:
        raise ValueError(f"unsupported timeframe: {timeframe}")
    if frame.empty:
        return empty_ohlcv()
    minutes = TIMEFRAME_MINUTES[timeframe]
    delta = pd.Timedelta(minutes=minutes)
    end_timestamp = pd.Timestamp(end)
    if end_timestamp.tzinfo is None:
        end_timestamp = end_timestamp.tz_localize("UTC")
    else:
        end_timestamp = end_timestamp.tz_convert("UTC")
    data = frame.copy()
    data.index = pd.to_datetime(data.index, utc=True)
    data = data[~data.index.duplicated(keep="last")].sort_index()
    if len(data.index) > 1:
        source_minutes = max(1, int(data.index.to_series().diff().min().total_seconds() // 60))
    else:
        source_minutes = 15
    source_delta = pd.Timedelta(minutes=source_minutes)
    data = data[data.index + source_delta <= end_timestamp]
    if timeframe == "M15":
        return data
    expected_bars = max(1, minutes // source_minutes)
    groups = data.index.floor(f"{minutes}min")
    counts = data.groupby(groups).size()
    data = data.groupby(groups).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )
    data = data[counts == expected_bars]
    data = data[data.index + delta <= end_timestamp]
    data.index.name = "timestamp"
    return data


class BingxPublicClient:
    def __init__(self, exchange=None):
        if exchange is None:
            import ccxt

            exchange = ccxt.bingx(
                {
                    "enableRateLimit": True,
                    "timeout": 30000,
                    "options": {"defaultType": "swap"},
                }
            )
        self.exchange = exchange

    def market_spec(self, symbol: str) -> InstrumentSpec:
        market = self.exchange.market(symbol)
        precision = market.get("precision") or {}
        limits = market.get("limits") or {}
        amount_limits = limits.get("amount") or {}
        default_quantity = 0.001
        minimum = float(amount_limits.get("min") or default_quantity)
        step = precision_step(precision.get("amount"), default_quantity)
        price_step = precision_step(precision.get("price"), 0.01)
        return InstrumentSpec(
            symbol=symbol,
            contract_size=float(market.get("contractSize") or 1.0),
            min_quantity=minimum,
            quantity_step=step,
            price_step=price_step,
            max_quantity=float(amount_limits.get("max") or 1000000.0),
        )

    def fetch_universe(self, min_daily_volume_usdt: float = 20_000_000) -> list[CoinRecord]:
        markets = self.exchange.load_markets()
        records = []
        for coin, mapped_symbol in COIN_SYMBOLS.items():
            candidates = list(dict.fromkeys((mapped_symbol, f"{coin}/USDT:USDT")))
            symbol = next((candidate for candidate in candidates if candidate in markets), None)
            if symbol is None:
                records.append(CoinRecord(coin, None, 0.0, False, error="USDT-M market not found"))
                continue
            try:
                ticker = self.exchange.fetch_ticker(symbol)
                volume = float(ticker.get("quoteVolume") or 0)
                records.append(
                    CoinRecord(
                        coin=coin,
                        symbol=symbol,
                        spec=self.market_spec(symbol),
                        quote_volume_usdt=volume,
                        eligible=volume >= min_daily_volume_usdt,
                    )
                )
            except Exception as exc:
                records.append(CoinRecord(coin, symbol, 0.0, False, error=f"{type(exc).__name__}: {exc}"))
        return records

    def fetch_ohlcv_15m(
        self,
        symbol: str,
        start: datetime,
        end: datetime,
        cache_dir: str | Path = DEFAULT_CACHE_DIR,
        refresh: bool = False,
    ) -> pd.DataFrame:
        cache_path = Path(cache_dir) / f"{safe_symbol(symbol)}_15m.csv"
        if cache_path.exists() and not refresh:
            cached = _read_ohlcv_cache(cache_path)
            if not cached.empty:
                return resample_closed(cached, "M15", end).loc[start:end]
        start_ms = int(pd.Timestamp(start).timestamp() * 1000)
        end_ms = int(pd.Timestamp(end).timestamp() * 1000)
        interval_ms = 15 * 60 * 1000
        cursor = start_ms
        rows = []
        while cursor < end_ms:
            batch = self.exchange.fetch_ohlcv(symbol, "15m", since=cursor, limit=1000)
            if not batch:
                break
            rows.extend(batch)
            next_cursor = int(batch[-1][0]) + interval_ms
            if next_cursor <= cursor:
                raise RuntimeError(f"OHLCV pagination did not advance for {symbol}")
            cursor = next_cursor
            if len(batch) < 1000:
                break
            time.sleep(0.05)
        frame = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
        if frame.empty:
            if cache_path.exists():
                return _read_ohlcv_cache(cache_path).loc[start:end]
            return empty_ohlcv()
        frame["timestamp"] = pd.to_datetime(frame["timestamp"], unit="ms", utc=True)
        frame = frame.drop_duplicates("timestamp", keep="last").sort_values("timestamp").set_index("timestamp")
        frame = frame[(frame.index >= pd.Timestamp(start)) & (frame.index < pd.Timestamp(end))]
        frame = frame[frame.index + pd.Timedelta(minutes=15) <= pd.Timestamp(end)]
        _write_ohlcv_cache(cache_path, frame)
        return frame

    def fetch_funding(
        self,
        symbol: str,
        start: datetime,
        end: datetime,
        cache_dir: str | Path = DEFAULT_CACHE_DIR,
        refresh: bool = False,
    ) -> pd.DataFrame:
        cache_path = Path(cache_dir) / f"{safe_symbol(symbol)}_funding.csv"
        if cache_path.exists() and not refresh:
            cached = _read_funding_cache(cache_path)
            if not cached.empty:
                return cached.loc[start:end]
        rows = self.exchange.fetch_funding_rate_history(symbol, since=int(pd.Timestamp(start).timestamp() * 1000), limit=1000)
        records = []
        for row in rows:
            timestamp = pd.to_datetime(row["timestamp"], unit="ms", utc=True)
            if pd.Timestamp(start) <= timestamp <= pd.Timestamp(end):
                records.append({"timestamp": timestamp, "rate": float(row["fundingRate"])})
        frame = pd.DataFrame(records, columns=["timestamp", "rate"])
        if frame.empty:
            return pd.DataFrame(columns=["rate"], index=pd.DatetimeIndex([], tz="UTC", name="timestamp"))
        frame = frame.drop_duplicates("timestamp", keep="last").sort_values("timestamp").set_index("timestamp")
        _write_funding_cache(cache_path, frame)
        return frame
