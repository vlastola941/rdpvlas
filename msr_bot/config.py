import os
from dataclasses import dataclass
from typing import Mapping


RESEARCH_RISK_BY_PAIR = {
    "DOGE/USDT": 0.40,
    "BTC/USDT": 0.30,
    "BNB/USDT": 0.30,
    "LINK/USDT": 0.30,
    "HYPE/USDT": 0.30,
    "ADA/USDT": 0.25,
    "AVAX/USDT": 0.25,
    "SOL/USDT": 0.25,
    "ETH/USDT": 0.20,
}

OOS_QUALIFIED_SYMBOLS: list[str] = []
DEFAULT_RISK_BY_PAIR = {
    symbol: RESEARCH_RISK_BY_PAIR[symbol]
    for symbol in OOS_QUALIFIED_SYMBOLS
}


@dataclass(frozen=True)
class SafetySettings:
    use_sandbox: bool = True
    allow_live_trading: bool = False
    leverage: int = 5


def env_flag(name: str, default: bool, environ: Mapping[str, str] | None = None) -> bool:
    env = os.environ if environ is None else environ
    value = env.get(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean value")


def load_safety_settings(environ: Mapping[str, str] | None = None) -> SafetySettings:
    env = os.environ if environ is None else environ
    use_sandbox = env_flag("USE_SANDBOX", True, env)
    allow_live = env_flag("ALLOW_LIVE_TRADING", False, env)
    if not use_sandbox and not allow_live:
        raise RuntimeError("Real trading requires ALLOW_LIVE_TRADING=True")
    try:
        leverage = int(env.get("BINGX_LEVERAGE", "5"))
    except (TypeError, ValueError) as exc:
        raise ValueError("BINGX_LEVERAGE must be an integer") from exc
    if leverage <= 0:
        raise ValueError("BINGX_LEVERAGE must be positive")
    return SafetySettings(use_sandbox=use_sandbox, allow_live_trading=allow_live, leverage=leverage)
