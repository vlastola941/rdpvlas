import math
from dataclasses import dataclass

from .config import BotConfig
from .data import is_prematch_future, parse_datetime
from .math_engine import (
    devig,
    expected_value,
    expected_value_dnb,
    expected_value_total,
    kelly_stake_pct,
    validate_probabilities,
)
from .risk import RiskManager, select_top_candidates


@dataclass
class Candidate:
    sport: str
    match: str
    pick: str
    market: str
    side: str
    line: float | None
    odds: float
    prob_win: float
    prob_loss: float
    prob_push: float
    ev_pct: float
    stake_pct: float
    reason: str


def _valid_probabilities(probabilities) -> bool:
    try:
        validate_probabilities(list(probabilities))
    except (TypeError, ValueError):
        return False
    return True


def market_probabilities(match: dict) -> dict:
    provided = match.get("probabilities", {}) or {}
    if "home" in provided and "away" in provided:
        result = {"home": provided["home"], "away": provided["away"]}
        if "draw" in provided:
            result["draw"] = provided["draw"]
        return result if _valid_probabilities(result.values()) else {}
    odds = match.get("odds", {})
    try:
        if all(key in odds for key in ["home", "draw", "away"]):
            home, draw, away = devig([odds["home"], odds["draw"], odds["away"]])
            return {"home": home, "draw": draw, "away": away}
        if all(key in odds for key in ["home", "away"]):
            home, away = devig([odds["home"], odds["away"]])
            return {"home": home, "away": away}
    except (TypeError, ValueError):
        return {}
    return {}


def total_probabilities(match: dict) -> dict:
    provided = match.get("probabilities", {}) or {}
    line = match.get("lines", {}).get("total")
    if line is None:
        return {}
    if "over" in provided and "under" in provided:
        if "push" in provided:
            push = provided["push"]
        elif abs(line - round(line)) > 1e-9:
            push = 0.0
        else:
            return {}
        result = {"over": provided["over"], "under": provided["under"], "push": push}
        return result if _valid_probabilities(result.values()) else {}
    odds = match.get("odds", {})
    if not all(key in odds for key in ["over", "under"]) or odds["over"] <= 1 or odds["under"] <= 1:
        return {}
    if abs(line - round(line)) <= 1e-9:
        return {}
    implied_over = 1 / odds["over"]
    implied_under = 1 / odds["under"]
    scale = 1 / (implied_over + implied_under)
    result = {"over": implied_over * scale, "under": implied_under * scale, "push": 0.0}
    return result if _valid_probabilities(result.values()) else {}


def spread_probabilities(match: dict, side: str) -> dict:
    provided = match.get("probabilities", {}) or {}
    prefix = f"spread_{side}"
    line = match.get("lines", {}).get(prefix)
    if line is None:
        return {}
    keys = [f"{prefix}_win", f"{prefix}_loss", f"{prefix}_push"]
    if all(key in provided for key in keys[:2]):
        if f"{prefix}_push" in provided:
            push = provided[f"{prefix}_push"]
        elif abs(line - round(line)) > 1e-9:
            push = 0.0
        else:
            return {}
        result = {keys[0]: provided[keys[0]], keys[1]: provided[keys[1]], keys[2]: push}
        return result if _valid_probabilities(result.values()) else {}
    odds = match.get("odds", {})
    other_side = "away" if side == "home" else "home"
    other_prefix = f"spread_{other_side}"
    if not all(key in odds for key in [prefix, other_prefix]) or odds[prefix] <= 1 or odds[other_prefix] <= 1:
        return {}
    if abs(line - round(line)) <= 1e-9:
        return {}
    implied_win = 1 / odds[prefix]
    implied_loss = 1 / odds[other_prefix]
    scale = 1 / (implied_win + implied_loss)
    result = {keys[0]: implied_win * scale, keys[1]: implied_loss * scale, keys[2]: 0.0}
    return result if _valid_probabilities(result.values()) else {}


def make_candidate(match: dict, config: BotConfig, market: str, side: str, line, odds: float, prob_win: float, prob_loss: float, prob_push: float, ev_pct: float, pick: str):
    if not math.isfinite(ev_pct) or ev_pct < config.min_ev_pct or ev_pct > config.max_realistic_ev_pct:
        return None
    try:
        stake = kelly_stake_pct(
            prob_win,
            odds,
            prob_loss=prob_loss,
            prob_push=prob_push,
            fraction=config.kelly_fraction,
            max_stake_pct=config.max_stake_pct,
        )
    except (TypeError, ValueError):
        return None
    if not math.isfinite(stake) or stake <= 0:
        return None
    return Candidate(
        sport=match["sport"],
        match=f"{match['home']} - {match['away']}",
        pick=pick,
        market=market,
        side=side,
        line=line,
        odds=odds,
        prob_win=prob_win,
        prob_loss=prob_loss,
        prob_push=prob_push,
        ev_pct=ev_pct,
        stake_pct=stake,
        reason=f"{market} {side} | p={prob_win:.3f} | EV={ev_pct:.2f}%",
    )


def build_candidates(match: dict, config: BotConfig) -> list[Candidate]:
    candidates = []
    odds = match.get("odds", {})
    lines = match.get("lines", {})
    ml = market_probabilities(match)
    if ml:
        for side in ["home", "away", "draw"]:
            if side not in ml or side not in odds or odds[side] <= 1:
                continue
            prob_win = ml[side]
            prob_loss = 1 - prob_win
            ev_pct = expected_value(prob_win, odds[side], prob_loss=prob_loss) * 100
            if side == "home":
                pick = f"Победа {match['home']}"
            elif side == "away":
                pick = f"Победа {match['away']}"
            else:
                pick = "Ничья"
            candidate = make_candidate(match, config, "ML", side, None, odds[side], prob_win, prob_loss, 0.0, ev_pct, pick)
            if candidate:
                candidates.append(candidate)
        if "draw" in ml:
            for side in ["home", "away"]:
                odds_key = f"dnb_{side}"
                if odds_key not in odds or odds[odds_key] <= 1:
                    continue
                if side == "home":
                    ev_pct = expected_value_dnb(ml["home"], ml["draw"], ml["away"], odds[odds_key]) * 100
                    prob_win, prob_loss = ml["home"], ml["away"]
                    pick = f"Фора {match['home']} (0)"
                else:
                    ev_pct = expected_value_dnb(ml["away"], ml["draw"], ml["home"], odds[odds_key]) * 100
                    prob_win, prob_loss = ml["away"], ml["home"]
                    pick = f"Фора {match['away']} (0)"
                candidate = make_candidate(
                    match,
                    config,
                    "DNB",
                    side,
                    0.0,
                    odds[odds_key],
                    prob_win,
                    prob_loss,
                    ml["draw"],
                    ev_pct,
                    pick,
                )
                if candidate:
                    candidates.append(candidate)
    total = total_probabilities(match)
    if total:
        for side in ["over", "under"]:
            if side not in odds or odds[side] <= 1:
                continue
            ev_pct = expected_value_total(total["over"], total["under"], total["push"], odds[side], side) * 100
            prob_win = total[side]
            prob_loss = total["under"] if side == "over" else total["over"]
            pick = f"Тотал {'Больше' if side == 'over' else 'Меньше'} {lines.get('total')}"
            candidate = make_candidate(
                match,
                config,
                "TOTAL",
                side,
                lines.get("total"),
                odds[side],
                prob_win,
                prob_loss,
                total["push"],
                ev_pct,
                pick,
            )
            if candidate:
                candidates.append(candidate)
    for side in ["home", "away"]:
        spread = spread_probabilities(match, side)
        odds_key = f"spread_{side}"
        if not spread or odds_key not in odds or odds[odds_key] <= 1:
            continue
        prefix = f"spread_{side}"
        ev_pct = expected_value(
            spread[f"{prefix}_win"],
            odds[odds_key],
            prob_loss=spread[f"{prefix}_loss"],
            prob_push=spread[f"{prefix}_push"],
        ) * 100
        line = lines.get(f"spread_{side}")
        pick = f"Фора {side} ({line})"
        candidate = make_candidate(
            match,
            config,
            "SPREAD",
            side,
            line,
            odds[odds_key],
            spread[f"{prefix}_win"],
            spread[f"{prefix}_loss"],
            spread[f"{prefix}_push"],
            ev_pct,
            pick,
        )
        if candidate:
            candidates.append(candidate)
    return candidates


def scan(matches: list[dict], config: BotConfig, now=None):
    candidates = []
    for match in matches:
        if not is_prematch_future(match.get("commence_time"), now):
            continue
        candidates.extend(build_candidates(match, config))
    return candidates, select_top_candidates(candidates, config)


def settle_candidate(candidate: Candidate, match: dict) -> str | None:
    if "home_score" not in match or "away_score" not in match:
        return None
    home_score = match["home_score"]
    away_score = match["away_score"]
    if candidate.market == "ML":
        if candidate.side == "draw":
            return "win" if home_score == away_score else "loss"
        if candidate.side == "home":
            return "win" if home_score > away_score else "loss"
        return "win" if away_score > home_score else "loss"
    if candidate.market == "DNB":
        if home_score == away_score:
            return "push"
        if candidate.side == "home":
            return "win" if home_score > away_score else "loss"
        return "win" if away_score > home_score else "loss"
    if candidate.market == "TOTAL":
        if candidate.line is None:
            return None
        total = home_score + away_score
        if total == candidate.line:
            return "push"
        if candidate.side == "over":
            return "win" if total > candidate.line else "loss"
        return "win" if total < candidate.line else "loss"
    if candidate.market == "SPREAD":
        if candidate.line is None:
            return None
        if candidate.side == "home":
            margin = home_score - away_score + candidate.line
        else:
            margin = away_score - home_score + candidate.line
        if margin == 0:
            return "push"
        return "win" if margin > 0 else "loss"
    return None


def backtest(matches: list[dict], config: BotConfig) -> dict:
    timed_matches = []
    for match in matches:
        timestamp = parse_datetime(match.get("commence_time"))
        if timestamp is not None:
            timed_matches.append((timestamp, match))
    timed_matches.sort(key=lambda item: item[0])

    records = []
    risk = RiskManager(config=config)
    current_day = None
    daily_exposure = 0.0
    per_sport = {}
    for timestamp, match in timed_matches:
        day = timestamp.date().isoformat()
        if day != current_day:
            current_day = day
            daily_exposure = 0.0
            per_sport = {}
        if not risk.can_place(timestamp):
            continue
        candidates = sorted(build_candidates(match, config), key=lambda candidate: candidate.ev_pct, reverse=True)
        for candidate in candidates:
            if per_sport.get(candidate.sport, 0) >= config.max_bets_per_sport:
                continue
            if daily_exposure + candidate.stake_pct > config.max_daily_exposure_pct + 1e-9:
                continue
            result = settle_candidate(candidate, match)
            if result is None:
                continue
            if result == "win":
                pnl_pct = candidate.stake_pct * (candidate.odds - 1)
            elif result == "loss":
                pnl_pct = -candidate.stake_pct
            else:
                pnl_pct = 0.0
            risk.register_pnl(pnl_pct, timestamp)
            daily_exposure += candidate.stake_pct
            per_sport[candidate.sport] = per_sport.get(candidate.sport, 0) + 1
            records.append(
                {
                    "time": timestamp.isoformat(),
                    "sport": candidate.sport,
                    "match": candidate.match,
                    "pick": candidate.pick,
                    "market": candidate.market,
                    "odds": candidate.odds,
                    "stake_pct": candidate.stake_pct,
                    "result": result,
                    "pnl_pct": pnl_pct,
                }
            )
            break

    total_stake = sum(record["stake_pct"] for record in records)
    net_pnl = sum(record["pnl_pct"] for record in records)
    wins = sum(record["result"] == "win" for record in records)
    metrics = {
        "bets": len(records),
        "total_stake_pct": total_stake,
        "net_pnl_pct": net_pnl,
        "roi_pct": net_pnl / total_stake * 100 if total_stake > 0 else 0.0,
        "win_rate_pct": wins / len(records) * 100 if records else 0.0,
        "max_drawdown_pct": risk.max_drawdown_pct,
        "final_equity": risk.equity,
    }
    return {"records": records, "metrics": metrics}
