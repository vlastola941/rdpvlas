def calculate_position_size(balance, entry_price, stop_price, risk_pct, max_notional_usdt, amount_to_precision):
    if balance < 0 or entry_price <= 0 or stop_price <= 0:
        raise ValueError("invalid balance or price")
    if risk_pct <= 0 or max_notional_usdt <= 0:
        raise ValueError("invalid risk settings")
    distance = abs(entry_price - stop_price) / entry_price
    if distance <= 0:
        raise ValueError("stop must differ from entry")
    risk_usdt = balance * risk_pct / 100.0
    notional = min(risk_usdt / distance, max_notional_usdt)
    size = float(amount_to_precision(notional / entry_price))
    return size, risk_usdt, distance
