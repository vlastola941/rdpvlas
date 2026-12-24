# Gold trading bot research

Исходная версия сохранена в `baseline/autonomous_gold_ws_bot.py`.

**Важно:** это research/paper-версия, а не прибыльный торговый робот. Реальные ордера она не отправляет. На проверенной истории edge не подтверждён; см. [docs/RESEARCH.md](docs/RESEARCH.md).

## Что изменено

- Closed M15-свечи и вход на следующей свече без lookahead.
- H1-тренд строится из тех же M15-данных и используется только после закрытия H1-свечи.
- EMA, ADX, RSI и ATR с warmup.
- Три режима входа: `both`, `pullback`, `breakout`.
- Фиксированный риск от депозита, дневной loss-limit и drawdown-lock.
- Commission и slippage в backtest.
- Отдельный holdout-период и метрики в R.
- Cross-platform paper-режим без Windows-попап и beep.
- DXY и серебро из основного входа убраны: исходная корреляция была несинхронизирована, а отсутствие данных пропускало фильтр.

## Стратегия

- H1: цена выше/ниже EMA50 и наклон EMA50.
- M15: EMA20, ADX14 >= 20, RSI14 по направлению сделки.
- Вход: EMA-cross/pullback, Donchian breakout или их комбинация.
- SL: 1.5 ATR; TP: 2.5R; BE после 1R.
- Опционально: ATR-trailing вместо фиксированного TP.
- Сессия: 07:00–18:00 UTC, будни.

## Запуск

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

Backtest:

```bash
python -m goldbot backtest --csv data/paxg_15m.csv
python -m goldbot backtest --csv data/paxg_15m.csv --entry-mode pullback
python -m goldbot backtest --csv data/paxg_15m.csv --entry-mode pullback --use-trailing --no-tp
```

Paper-режим на Binance PAXGUSDT, только виртуальные позиции:

```bash
python -m goldbot paper --once
python -m goldbot paper
```

Формат CSV: `timestamp,open,high,low,close,volume`; колонка `time` также поддерживается.

## Концептуальные источники

- [Trend Following Strategy: Entries, Exits, Sizing](https://www.cmelitegroup.com/knowledge-hub/trend-following/)
- [Backtrader Trend Following Strategy Series](https://backtrader.readthedocs.io/en/latest/strategies-series/en/01-trend-following.html)

PAXGUSDT — токенизированное золото, а не идентичный XAUUSD. Результаты могут не переноситься на другой брокер или инструмент.
