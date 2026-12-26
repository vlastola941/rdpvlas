import math


def adx_entry_mode(adx, previous="limit"):
    if adx is None:
        return "unknown"
    try:
        value = float(adx)
    except (TypeError, ValueError):
        return "unknown"
    if not math.isfinite(value):
        return "unknown"
    if value < 20:
        return "chop"
    if value >= 25:
        return "limit"
    return previous if previous in {"limit", "market"} else "limit"
