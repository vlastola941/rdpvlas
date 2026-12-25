from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import time

import pandas as pd

from .sectors import asset_from_symbol, is_crypto_usdt_symbol, sector_for_symbol


@dataclass(frozen=True)
class LiquidCoin:
    symbol: str
    asset: str
    sector: str
    quote_volume_usdt: float


def select_liquid_universe(tickers: dict, min_daily_volume_usdt: float = 10_000_000, max_coins: int = 24, mandatory_symbols=()) -> list[LiquidCoin]:
    if max_coins < 1:
        raise ValueError("max_coins must be positive")
    records = {}
    for symbol, ticker in tickers.items():
        if not is_crypto_usdt_symbol(symbol):
            continue
        volume = float(ticker.get("quoteVolume") or 0)
        records[symbol] = LiquidCoin(symbol, asset_from_symbol(symbol), sector_for_symbol(symbol), volume)
    mandatory = set(mandatory_symbols)
    eligible = [record for record in records.values() if record.quote_volume_usdt >= min_daily_volume_usdt]
    eligible.sort(key=lambda record: record.quote_volume_usdt, reverse=True)
    selected = []
    selected_symbols = set()
    for sector in ("L1", "L2", "DeFi", "AI", "Meme", "Payment"):
        for record in [item for item in eligible if item.sector == sector][:2]:
            selected.append(record)
            selected_symbols.add(record.symbol)
    for record in eligible:
        if len(selected) >= max_coins:
            break
        if record.symbol not in selected_symbols:
            selected.append(record)
            selected_symbols.add(record.symbol)
    for symbol in sorted(mandatory):
        if symbol in records and symbol not in selected_symbols:
            if len(selected) >= max_coins:
                selected.pop()
            selected.append(records[symbol])
            selected_symbols.add(symbol)
    selected = selected[:max_coins]
    return sorted(selected, key=lambda record: record.quote_volume_usdt, reverse=True)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def complete_bar_end(now: datetime | None = None, timeframe_minutes: int = 15) -> datetime:
    current = now or utc_now()
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    else:
        current = current.astimezone(timezone.utc)
    interval_seconds = timeframe_minutes * 60
    floor_timestamp = int(current.timestamp()) - int(current.timestamp()) % interval_seconds
    floor = datetime.fromtimestamp(floor_timestamp, timezone.utc)
    return floor - pd.Timedelta(minutes=timeframe_minutes)


def safe_symbol(symbol: str) -> str:
    return symbol.replace("/", "_").replace(":", "_").replace("*", "_")


def ohlcv_frame(rows: list) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
    if frame.empty:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"], index=pd.DatetimeIndex([], tz="UTC"))
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], unit="ms", utc=True)
    frame = frame.drop_duplicates("timestamp", keep="last").sort_values("timestamp")
    return frame.set_index("timestamp")


def read_ohlcv_cache(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    frame = pd.read_csv(path)
    if frame.empty:
        return pd.DataFrame()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    return frame.drop_duplicates("timestamp", keep="last").sort_values("timestamp").set_index("timestamp")


def write_ohlcv_cache(path: Path, frame: pd.DataFrame):
    path.parent.mkdir(parents=True, exist_ok=True)
    output = frame.rename_axis("timestamp").reset_index()
    output["timestamp"] = output["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    output.to_csv(path, index=False)


TIMEFRAME_MINUTES = {"15m": 15, "1h": 60, "4h": 240, "1d": 1440}


def timeframe_minutes(timeframe: str) -> int:
    if timeframe not in TIMEFRAME_MINUTES:
        raise ValueError(f"unsupported timeframe: {timeframe}")
    return TIMEFRAME_MINUTES[timeframe]


def historical_daily_volume_usdt(frame: pd.DataFrame, start, end, timeframe: str = "15m") -> float:
    if frame.empty:
        return 0.0
    period = frame.loc[start:end]
    if period.empty:
        return 0.0
    quote_volume = period["volume"].astype(float) * period["close"].astype(float)
    elapsed_days = max((period.index[-1] - period.index[0]).total_seconds() / 86400 + timeframe_minutes(timeframe) / 1440, 1 / 96)
    return float(quote_volume.sum() / elapsed_days)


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

    def fetch_tickers(self) -> dict:
        return self.exchange.fetch_tickers()

    def fetch_ohlcv(self, symbol: str, start: datetime, end: datetime, cache_dir: Path, refresh: bool = False, timeframe: str = "15m") -> pd.DataFrame:
        minutes = timeframe_minutes(timeframe)
        suffix = "15m" if timeframe == "15m" else timeframe
        path = cache_dir / f"{safe_symbol(symbol)}_{suffix}.csv"
        cached = read_ohlcv_cache(path)
        if not refresh and not cached.empty and cached.index.min() <= start and cached.index.max() >= end - pd.Timedelta(minutes=minutes):
            return cached.loc[start:end]
        interval_ms = minutes * 60 * 1000
        cursor = int(start.timestamp() * 1000)
        end_ms = int(end.timestamp() * 1000)
        rows = []
        while cursor < end_ms:
            batch = self.exchange.fetch_ohlcv(symbol, timeframe, since=cursor, limit=1000)
            if not batch:
                break
            rows.extend(row for row in batch if int(row[0]) < end_ms)
            if len(batch) < 1000:
                break
            next_cursor = int(batch[-1][0]) + interval_ms
            if next_cursor <= cursor:
                raise RuntimeError(f"OHLCV pagination did not advance for {symbol}")
            cursor = next_cursor
            time.sleep(0.05)
        fresh = ohlcv_frame(rows)
        if fresh.empty and cached.empty:
            return ohlcv_frame([])
        if not cached.empty and not fresh.empty:
            fresh = pd.concat([cached, fresh])
            fresh = fresh.loc[~fresh.index.duplicated(keep="last")].sort_index()
        elif not cached.empty:
            fresh = cached
        write_ohlcv_cache(path, fresh)
        return fresh.loc[start:end]

    def fetch_funding(self, symbol: str, start: datetime, end: datetime, cache_dir: Path, refresh: bool = False) -> pd.DataFrame:
        path = cache_dir / f"{safe_symbol(symbol)}_funding.csv"
        if path.exists() and not refresh:
            cached = pd.read_csv(path)
            if not cached.empty:
                cached["timestamp"] = pd.to_datetime(cached["timestamp"], utc=True)
                cached = cached.set_index("timestamp").sort_index()
                if cached.index.min() <= start and cached.index.max() >= end - pd.Timedelta(hours=8):
                    return cached.loc[start:end]
        since = int(start.timestamp() * 1000)
        rows = self.exchange.fetch_funding_rate_history(symbol, since=since, limit=1000)
        records = [
            {"timestamp": pd.to_datetime(row["timestamp"], unit="ms", utc=True), "rate": float(row["fundingRate"])}
            for row in rows
            if start <= pd.to_datetime(row["timestamp"], unit="ms", utc=True) <= end
        ]
        frame = pd.DataFrame(records, columns=["timestamp", "rate"]).set_index("timestamp") if records else pd.DataFrame(columns=["rate"])
        if not frame.empty:
            frame = frame[~frame.index.duplicated(keep="last")].sort_index()
            path.parent.mkdir(parents=True, exist_ok=True)
            output = frame.rename_axis("timestamp").reset_index()
            output["timestamp"] = output["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            output.to_csv(path, index=False)
        return frame.loc[start:end] if not frame.empty else frame
