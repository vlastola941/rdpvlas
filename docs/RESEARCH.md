# Research results

Данные: Binance PAXGUSDT, M15, 2026-06-01 — 2026-12-24, 19 777 свечей.
Первые 80% — train, последние 20% — holdout. Risk per trade 0.5%, commission 5 bps, slippage 5 bps.

| Variant | Train return | Train PF | Holdout return | Holdout PF | Holdout trades |
|---|---:|---:|---:|---:|---:|
| both + fixed TP | -5.99% | 0.57 | -6.39% | 0.48 | 31 |
| pullback + fixed TP | -4.32% | 0.48 | -4.71% | 0.44 | 21 |
| breakout + fixed TP | -6.41% | 0.49 | -6.19% | 0.45 | 26 |
| pullback + ATR trailing | -4.77% | 0.41 | -4.59% | 0.41 | 21 |

Вывод: подтверждённого преимущества нет. Параметры не подбирались для получения прибыли, потому что это было бы overfitting. Версию нельзя считать готовой к реальной торговле.

Следующие шаги для исследования:

1. Проверить больше инструментов и режимов рынка.
2. Добавить явные news/volatility filters.
3. Сравнить с buy-and-hold и простыми baseline.
4. Провести walk-forward и parameter sensitivity.
5. Только после положительного out-of-sample результата провести paper forward-test.
