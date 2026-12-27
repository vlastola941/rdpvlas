import json
from datetime import datetime, timezone

import pandas as pd
import pytest

from martin_luk_sorokafin_research import compare
from martin_luk_sorokafin_research.market_data import (
    download_ohlcv,
    parse_yahoo_chart,
    read_ohlcv_csv,
    write_ohlcv_csv,
)
from martin_luk_sorokafin_research.synthetic import synthetic_frame


def chart_payload(include_missing=False):
    timestamps = [int(pd.Timestamp(f"2024-01-0{day} 14:30", tz="UTC").timestamp()) for day in (1, 2, 3)]
    if include_missing:
        quote = {
            "open": [None, 20.0, 22.0],
            "high": [None, 24.0, 26.0],
            "low": [None, 18.0, 20.0],
            "close": [None, 22.0, 24.0],
            "volume": [100.0, 200.0, 300.0],
        }
        adjusted = [10.0, 11.0, 12.0]
    else:
        quote = {
            "open": [20.0, 22.0, 24.0],
            "high": [24.0, 26.0, 28.0],
            "low": [18.0, 20.0, 22.0],
            "close": [22.0, 24.0, 26.0],
            "volume": [100.0, 200.0, 300.0],
        }
        adjusted = [11.0, 12.0, 13.0]
    return {
        "chart": {
            "result": [
                {
                    "timestamp": timestamps,
                    "indicators": {"quote": [quote], "adjclose": [{"adjclose": adjusted}]},
                }
            ]
        }
    }


def test_yahoo_parser_adjusts_remaining_rows_after_dropping_incomplete_bars():
    frame = parse_yahoo_chart(chart_payload(include_missing=True), adjusted=True)
    assert len(frame) == 2
    assert frame["close"].tolist() == pytest.approx([11.0, 12.0])
    assert frame["open"].tolist() == pytest.approx([10.0, 11.0])
    assert "adjclose" not in frame.columns


def test_yahoo_parser_excludes_unclosed_bars():
    frame = parse_yahoo_chart(
        chart_payload(),
        adjusted=False,
        interval="1d",
        now=datetime(2024, 1, 4, 12, tzinfo=timezone.utc),
    )
    assert len(frame) == 2
    assert frame.index.max() == pd.Timestamp("2024-01-02 14:30", tz="UTC")


def test_download_uses_yahoo_query2_and_closes_response():
    captured = {}

    class Response:
        def __init__(self):
            self.closed = False

        def read(self):
            return json.dumps(chart_payload()).encode("utf-8")

        def close(self):
            self.closed = True

    response = Response()

    def opener(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        return response

    frame = download_ohlcv(
        "QQQ",
        start="2024-01-01",
        end="2024-01-05",
        adjusted=False,
        opener=opener,
    )
    assert len(frame) == 3
    assert captured["timeout"] == 30
    assert captured["url"].startswith("https://query2.finance.yahoo.com/v8/finance/chart/QQQ?")
    assert "period1=" in captured["url"] and "period2=" in captured["url"]
    assert response.closed


def test_ohlcv_csv_roundtrip(tmp_path):
    frame = parse_yahoo_chart(chart_payload(), adjusted=False)
    path = tmp_path / "nested" / "QQQ.csv"
    write_ohlcv_csv(frame, path)
    restored = read_ohlcv_csv(path)
    assert restored.index.equals(frame.index)
    assert restored[["open", "high", "low", "close", "volume"]].equals(frame[["open", "high", "low", "close", "volume"]])


def test_real_study_cli_writes_cost_metadata_without_network(monkeypatch, tmp_path):
    def fake_download(ticker, **kwargs):
        assert ticker == "QQQ"
        return synthetic_frame(160, seed=0)

    monkeypatch.setattr(compare, "download_ohlcv", fake_download)
    output = tmp_path / "real-study.json"
    compare.main(
        [
            "--ticker",
            "QQQ",
            "--real-study",
            "--folds",
            "1",
            "--regime-period",
            "20",
            "--fee-bps",
            "1",
            "--slippage-bps",
            "2",
            "--spread-bps",
            "1",
            "--output",
            str(output),
        ]
    )
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["metadata"]["source"] == "yahoo_finance_query2"
    assert payload["metadata"]["fee_bps"] == 1.0
    assert payload["metadata"]["slippage_bps"] == 2.0
    assert payload["metadata"]["spread_bps"] == 1.0
    assert len(payload["summary"]) == 32
    assert "baseline" in {item["variant"] for item in payload["summary"]}
    assert any(item["variant"].endswith("+regime") for item in payload["summary"])
