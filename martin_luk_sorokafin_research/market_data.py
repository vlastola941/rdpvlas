from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

import pandas as pd


YAHOO_CHART_URL = "https://query2.finance.yahoo.com/v8/finance/chart/{ticker}"
DEFAULT_START = "2015-01-01"
INTERVAL_SECONDS = {
    "1m": 60,
    "2m": 120,
    "5m": 300,
    "15m": 900,
    "30m": 1800,
    "60m": 3600,
    "1h": 3600,
    "1d": 86400,
    "5d": 5 * 86400,
    "1wk": 7 * 86400,
}


def _utc_datetime(value) -> datetime:
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize("UTC")
    else:
        timestamp = timestamp.tz_convert("UTC")
    return timestamp.to_pydatetime()


def _period_timestamp(value) -> int:
    return int(_utc_datetime(value).timestamp())


def read_ohlcv_csv(path: str | Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    time_column = next((column for column in ("timestamp", "time", "date", "datetime") if column in frame.columns), None)
    if time_column is None:
        raise ValueError("input CSV needs a timestamp/time/date/datetime column")
    frame[time_column] = pd.to_datetime(frame[time_column], utc=True)
    frame = frame.set_index(time_column).sort_index()
    frame.index.name = "timestamp"
    return frame


def write_ohlcv_csv(frame: pd.DataFrame, path: str | Path) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    data = frame.copy()
    data.index = pd.to_datetime(data.index, utc=True)
    data = data.rename_axis("timestamp").reset_index()
    data["timestamp"] = data["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    data.to_csv(output, index=False)


def _closed_bars(frame: pd.DataFrame, interval: str, now: datetime) -> pd.DataFrame:
    seconds = INTERVAL_SECONDS.get(interval)
    if seconds is None or frame.empty:
        return frame
    delta = pd.Timedelta(seconds=seconds)
    return frame[frame.index + delta <= pd.Timestamp(now)]


def parse_yahoo_chart(payload: dict, adjusted: bool = True, interval: str = "1d", now=None) -> pd.DataFrame:
    chart = payload.get("chart") or {}
    if chart.get("error"):
        raise ValueError(f"Yahoo chart error: {chart['error']}")
    results = chart.get("result") or []
    if not results:
        raise ValueError("Yahoo chart response contains no result")
    result = results[0]
    timestamps = result.get("timestamp") or []
    indicators = result.get("indicators") or {}
    quotes = indicators.get("quote") or []
    if not timestamps or not quotes:
        raise ValueError("Yahoo chart response contains no OHLCV rows")
    quote = quotes[0]
    adjusted_close = (indicators.get("adjclose") or [{}])[0].get("adjclose") or []
    values = {
        "timestamp": pd.to_datetime(timestamps, unit="s", utc=True),
        "open": quote.get("open") or [],
        "high": quote.get("high") or [],
        "low": quote.get("low") or [],
        "close": quote.get("close") or [],
        "volume": quote.get("volume") or [],
        "adjclose": adjusted_close if len(adjusted_close) == len(timestamps) else [None] * len(timestamps),
    }
    frame = pd.DataFrame(values)
    for column in ("open", "high", "low", "close", "volume", "adjclose"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=["open", "high", "low", "close"]).sort_values("timestamp")
    frame = frame.drop_duplicates("timestamp", keep="last").set_index("timestamp")
    frame.index.name = "timestamp"
    if adjusted:
        if frame["adjclose"].isna().any():
            raise ValueError("adjusted prices requested but Yahoo adjclose is missing")
        factor = frame["adjclose"] / frame["close"].replace(0, pd.NA)
        for column in ("open", "high", "low", "close"):
            frame[column] = frame[column] * factor
    frame = frame.drop(columns=["adjclose"])
    frame = frame[(frame[["open", "high", "low", "close"]] > 0).all(axis=1)]
    frame["volume"] = frame["volume"].fillna(0.0)
    if now is not None:
        frame = _closed_bars(frame, interval, _utc_datetime(now))
    return frame


def download_ohlcv(
    ticker: str,
    interval: str = "1d",
    start=DEFAULT_START,
    end=None,
    adjusted: bool = True,
    timeout: int = 30,
    opener=None,
) -> pd.DataFrame:
    if not ticker or not ticker.strip():
        raise ValueError("ticker cannot be empty")
    now = datetime.now(timezone.utc)
    end_datetime = _utc_datetime(end) if end is not None else now
    start_datetime = _utc_datetime(start)
    if start_datetime >= end_datetime:
        raise ValueError("start must be before end")
    params = urlencode(
        {
            "period1": _period_timestamp(start_datetime),
            "period2": _period_timestamp(end_datetime),
            "interval": interval,
            "events": "history",
            "includeAdjustedClose": "true",
        }
    )
    url = YAHOO_CHART_URL.format(ticker=quote(ticker.strip(), safe="")) + "?" + params
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    open_request = opener or urlopen
    try:
        response = open_request(request, timeout=timeout)
        try:
            payload = json.loads(response.read().decode("utf-8"))
        finally:
            response.close()
    except Exception as exc:
        raise RuntimeError(f"unable to download {ticker} OHLCV from Yahoo Finance: {exc}") from exc
    return parse_yahoo_chart(payload, adjusted=adjusted, interval=interval, now=now)
