import time

import requests

from .data import is_prematch_future


def safe_get_json(url: str, params: dict | None = None, headers: dict | None = None, timeout: int = 18, retries: int = 3):
    for attempt in range(retries):
        try:
            response = requests.get(url, params=params, headers=headers, timeout=timeout)
            if response.status_code == 200:
                return response.json()
            if response.status_code in {429, 500, 502, 503, 504} and attempt < retries - 1:
                time.sleep(2**attempt)
                continue
            return None
        except requests.RequestException:
            if attempt < retries - 1:
                time.sleep(2**attempt)
                continue
            return None
    return None


def parse_h2h(markets: list[dict], home: str, away: str, is_soccer: bool) -> dict:
    for market in markets:
        if market.get("key") != "h2h":
            continue
        outcomes = {}
        for outcome in market.get("outcomes") or []:
            try:
                outcomes[outcome.get("name")] = float(outcome.get("price"))
            except (TypeError, ValueError):
                continue
        if is_soccer and all(key in outcomes for key in [home, "Draw", away]):
            return {"home": outcomes[home], "draw": outcomes["Draw"], "away": outcomes[away]}
        if not is_soccer and home in outcomes and away in outcomes and "Draw" not in outcomes:
            return {"home": outcomes[home], "away": outcomes[away]}
    return {}


def parse_totals(markets: list[dict]) -> tuple[dict, dict]:
    odds = {}
    lines = {}
    for market in markets:
        if market.get("key") != "totals":
            continue
        by_point = {}
        for outcome in market.get("outcomes") or []:
            try:
                point = float(outcome.get("point"))
                side = str(outcome.get("name", "")).lower()
                price = float(outcome.get("price"))
            except (TypeError, ValueError):
                continue
            if side in {"over", "under"}:
                by_point.setdefault(point, {})[side] = price
        for point, sides in sorted(by_point.items()):
            if "over" in sides and "under" in sides:
                odds["over"] = sides["over"]
                odds["under"] = sides["under"]
                lines["total"] = point
                return odds, lines
    return odds, lines


def parse_spreads(markets: list[dict], home: str, away: str) -> tuple[dict, dict]:
    odds = {}
    lines = {}
    for market in markets:
        if market.get("key") != "spreads":
            continue
        home_outcome = next((item for item in market.get("outcomes") or [] if item.get("name") == home), None)
        away_outcome = next((item for item in market.get("outcomes") or [] if item.get("name") == away), None)
        if not home_outcome or not away_outcome:
            continue
        try:
            home_point = float(home_outcome.get("point"))
            away_point = float(away_outcome.get("point"))
            odds["spread_home"] = float(home_outcome.get("price"))
            odds["spread_away"] = float(away_outcome.get("price"))
            lines["spread_home"] = home_point
            lines["spread_away"] = away_point
            return odds, lines
        except (TypeError, ValueError):
            continue
    return odds, lines


class TheOddsApiClient:
    def __init__(self, api_key: str):
        if not api_key:
            raise RuntimeError("THE_ODDS_API_KEY is required")
        self.api_key = api_key

    def fetch_matches(self, sport_key: str, is_soccer: bool = False) -> list[dict]:
        url = f"https://the-odds-api.com/v4/sports/{sport_key}/odds/"
        params = {
            "apiKey": self.api_key,
            "regions": "eu",
            "markets": "h2h,totals,spreads",
            "oddsFormat": "decimal",
        }
        events = safe_get_json(url, params=params)
        if not events:
            return []
        matches = []
        for event in events:
            if not is_prematch_future(event.get("commence_time")):
                continue
            home = event.get("home_team")
            away = event.get("away_team")
            bookmaker = next((item for item in event.get("bookmakers") or [] if item.get("key") == "pinnacle"), None)
            if not bookmaker:
                continue
            markets = bookmaker.get("markets") or []
            odds = parse_h2h(markets, home, away, is_soccer)
            total_odds, total_lines = parse_totals(markets)
            spread_odds, spread_lines = parse_spreads(markets, home, away)
            odds.update(total_odds)
            odds.update(spread_odds)
            lines = {**total_lines, **spread_lines}
            if not odds:
                continue
            matches.append(
                {
                    "sport": sport_key,
                    "home": home,
                    "away": away,
                    "commence_time": event.get("commence_time"),
                    "odds": odds,
                    "lines": lines,
                    "probabilities": {},
                }
            )
        return matches
