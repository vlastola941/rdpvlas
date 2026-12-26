from dataclasses import replace
from pathlib import Path
import json
import urllib.parse
import urllib.request

import pandas as pd

from .backtest import InstrumentSpec


MT5_SPECS = {
    "XAUUSD": InstrumentSpec("XAUUSD", tick_size=0.01, tick_value=1.0, spread_ticks=2.0, slippage_bps=2.0),
    "EURUSD": InstrumentSpec("EURUSD", tick_size=0.00001, tick_value=1.0, spread_ticks=1.0, commission_bps=0.5, slippage_bps=1.0),
    "GBPUSD": InstrumentSpec("GBPUSD", tick_size=0.00001, tick_value=1.0, spread_ticks=1.0, commission_bps=0.5, slippage_bps=1.0),
    "USTEC": InstrumentSpec("USTEC", tick_size=0.1, tick_value=1.0, spread_ticks=5.0, slippage_bps=2.0),
}

RESEARCH_SPECS = {
    "XAUUSD": replace(MT5_SPECS["XAUUSD"], name="XAUUSD/GC=F proxy", tick_size=0.05, tick_value=5.0, spread_ticks=1.0),
    "EURUSD": MT5_SPECS["EURUSD"],
    "GBPUSD": MT5_SPECS["GBPUSD"],
    "USTEC": InstrumentSpec("USTEC/NQ=F proxy", tick_size=0.25, tick_value=5.0, spread_ticks=1.0, commission_bps=0.5, slippage_bps=2.0, min_volume=0.1, volume_step=0.1),
}

DATA_SOURCES = {
    "XAUUSD": {"yahoo": "GC=F", "proxy": "COMEX gold futures; not spot XAUUSD"},
    "EURUSD": {"yahoo": "EURUSD=X", "proxy": None},
    "GBPUSD": {"yahoo": "GBPUSD=X", "proxy": None},
    "USTEC": {"yahoo": "NQ=F", "proxy": "CME Nasdaq-100 futures; not MT5 USTEC CFD"},
}

TIMEFRAME_MINUTES = {"M15": 15, "H1": 60, "H4": 240}
DERIVED_TIMEFRAMES = {"H4"}


def normalize_ohlcv(frame: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    if timeframe not in TIMEFRAME_MINUTES:
        raise ValueError("timeframe must be M15, H1 or H4")
    required = {"open", "high", "low", "close"}
    if not required.issubset(frame.columns) or frame.empty:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"], index=pd.DatetimeIndex([], tz="UTC"))
    result = frame.copy()
    result.index = pd.to_datetime(result.index, utc=True)
    for column in required:
        result[column] = pd.to_numeric(result[column], errors="coerce")
    if "volume" not in result:
        result["volume"] = 0.0
    result["volume"] = pd.to_numeric(result["volume"], errors="coerce").fillna(0.0)
    result = result.dropna(subset=list(required))
    result = result[(result["high"] >= result[["open", "close"]].max(axis=1)) & (result["low"] <= result[["open", "close"]].min(axis=1))]
    result = result[(result["high"] >= result["low"]) & (result[["open", "high", "low", "close"]] > 0).all(axis=1)]
    minutes = TIMEFRAME_MINUTES[timeframe]
    result = result.groupby(result.index.floor(f"{minutes}min")).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )
    result.index.name = "timestamp"
    now = pd.Timestamp.now(tz="UTC")
    current_bar = now.floor(f"{minutes}min")
    return result.loc[result.index < current_bar].sort_index()


def load_ohlcv_csv(path: str | Path, timeframe: str = "H1") -> pd.DataFrame:
    frame = pd.read_csv(path)
    timestamp_column = next((column for column in ("timestamp", "time", "date", "datetime") if column in frame.columns), None)
    if timestamp_column is None:
        raise ValueError("CSV must contain timestamp, time, date or datetime")
    frame.index = pd.to_datetime(frame[timestamp_column], utc=True)
    return normalize_ohlcv(frame.drop(columns=[timestamp_column]), timeframe)


def _yahoo_url(symbol: str, interval: str, period: str) -> str:
    return f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol, safe='')}?range={period}&interval={interval}&events=history"


def fetch_yahoo_ohlcv(symbol: str, timeframe: str = "H1", period: str = "60d", cache_dir: str | Path | None = None, refresh: bool = False) -> pd.DataFrame:
    if timeframe not in TIMEFRAME_MINUTES:
        raise ValueError("timeframe must be M15, H1 or H4")
    cache_path = None
    if cache_dir is not None:
        cache_path = Path(cache_dir) / f"{symbol.replace('/', '_').replace('^', '')}_{timeframe}.csv"
        if cache_path.exists() and not refresh:
            return load_ohlcv_csv(cache_path, timeframe)
    if timeframe == "H4":
        h1_frame = fetch_yahoo_ohlcv(symbol, "H1", period, cache_dir, refresh)
        frame = normalize_ohlcv(h1_frame, "H4")
        if frame.empty:
            raise ValueError(f"Yahoo returned no complete H4 bars for {symbol}")
        if cache_path is not None:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            frame.rename_axis("timestamp").reset_index().to_csv(cache_path, index=False)
        return frame
    interval = {"M15": "15m", "H1": "1h"}[timeframe]
    request = urllib.request.Request(_yahoo_url(symbol, interval, period), headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=45) as response:
        payload = json.load(response)
    result = payload["chart"]["result"][0]
    timestamps = result.get("timestamp") or []
    quote = result["indicators"]["quote"][0]
    frame = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(timestamps, unit="s", utc=True),
            "open": quote.get("open", []),
            "high": quote.get("high", []),
            "low": quote.get("low", []),
            "close": quote.get("close", []),
            "volume": quote.get("volume", []),
        }
    )
    if frame.empty:
        raise ValueError(f"Yahoo returned no data for {symbol}")
    frame.index = pd.to_datetime(frame["timestamp"])
    frame = normalize_ohlcv(frame.drop(columns=["timestamp"]), timeframe)
    if frame.empty:
        raise ValueError(f"Yahoo returned no complete bars for {symbol}")
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        output = frame.rename_axis("timestamp").reset_index()
        output.to_csv(cache_path, index=False)
    return frame


def source_description(instrument: str) -> str:
    source = DATA_SOURCES[instrument]
    return f"Yahoo Finance {source['yahoo']}" + (f" ({source['proxy']})" if source["proxy"] else "")
