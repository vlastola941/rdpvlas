"""IS-only betting_v1 market hypothesis screen.

The input files are scanned once for structural audit and chronological match
references. Only the first 70% of matches are loaded for signals and metrics;
OOS rows are never used for model fitting or performance calculations. All
odds used by a signal are pre-match opening/closing columns; FTR or final scores
are used only to settle the bet. B1 and B2 take every qualifying outcome at
flat 1R per bet. B3 uses the opening favorite, a >7% open-to-close drop and
closing favorite odds <1.80, then takes the highest-EV opposite outcome using
closing Pinnacle no-margin fair probabilities and Max odds with EV > 0. B1 uses
AvgH/AvgD/AvgA exactly as named in the request. B2 uses closing Pinnacle fair
probabilities and Max odds with EV >= 0.03. Taken odds must be in [1.40, 4.50].
Win net R = (odds - 1) - 0.02; loss = -1 R. ROI_pct = 100 * mean net R.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

OUTCOMES = ("H", "D", "A")
OUTCOME_LABELS = {"H": "Home", "D": "Draw", "A": "Away"}
OPEN_COLS = {"H": "PSH", "D": "PSD", "A": "PSA"}
CLOSE_COLS = {"H": "PSCH", "D": "PSCD", "A": "PSCA"}
MAX_COLS = {"H": "MaxH", "D": "MaxD", "A": "MaxA"}
AVG_COLS = {"H": "AvgH", "D": "AvgD", "A": "AvgA"}
ODDS_COLUMNS = tuple(OPEN_COLS.values()) + tuple(CLOSE_COLS.values()) + tuple(MAX_COLS.values()) + tuple(AVG_COLUMNS for AVG_COLUMNS in AVG_COLS.values())
HYPOTHESES = ("B1", "B2", "B3")
MIN_ODDS = 1.40
MAX_ODDS = 4.50


@dataclass(frozen=True)
class MatchRef:
    dt: datetime
    file_index: int
    row_index: int
    league: str
    home: str
    away: str

    @property
    def key(self) -> tuple:
        return self.file_index, self.row_index


@dataclass(frozen=True)
class Match:
    ref: MatchRef
    row: dict

    @property
    def key(self) -> tuple:
        return self.ref.key


@dataclass(frozen=True)
class Bet:
    match: Match
    hypothesis: str
    outcome: str
    odds: float
    result: str
    net_r: float


def normalize_row(row: dict) -> dict:
    return {
        (key.strip() if key else key): value.strip() if isinstance(value, str) else value
        for key, value in row.items()
    }


def read_csv_rows(path: str):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        sample = handle.read(4096)
        handle.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(handle, dialect=dialect)
        for row_index, row in enumerate(reader):
            yield row_index, normalize_row(row)


def parse_dt(row: dict) -> datetime:
    date_value = row.get("Date", "")
    for date_format in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            date = datetime.strptime(date_value, date_format).date()
            break
        except ValueError:
            continue
    else:
        raise ValueError(f"Invalid date: {date_value}")
    time_value = row.get("Time") or "00:00"
    time = datetime.strptime(time_value, "%H:%M").time()
    return datetime.combine(date, time)


def number(row: dict, column: str, allow_zero: bool = False) -> float | None:
    value = row.get(column, "")
    if value is None or not str(value).strip():
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(parsed):
        return None
    if allow_zero:
        return parsed if parsed >= 0 else None
    return parsed if parsed > 0 else None


def result_for(row: dict) -> str | None:
    result = (row.get("FTR") or "").strip().upper()
    if result in OUTCOMES:
        return result
    home_goals = number(row, "FTHG", allow_zero=True)
    away_goals = number(row, "FTAG", allow_zero=True)
    if home_goals is None or away_goals is None:
        return None
    if home_goals > away_goals:
        return "H"
    if home_goals < away_goals:
        return "A"
    return "D"


def scan_inputs(paths: list[str]) -> tuple[list[MatchRef], dict]:
    refs = []
    missing_odds = {column: 0 for column in ODDS_COLUMNS}
    missing_results = 0
    bad_dates = 0
    duplicate_keys = 0
    seen_keys = set()
    files = []
    for file_index, path in enumerate(paths):
        file_count = 0
        file_start = None
        file_end = None
        for row_index, row in read_csv_rows(path):
            try:
                dt = parse_dt(row)
            except (ValueError, TypeError):
                bad_dates += 1
                continue
            ref = MatchRef(
                dt=dt,
                file_index=file_index,
                row_index=row_index,
                league=row.get("Div", ""),
                home=row.get("HomeTeam", ""),
                away=row.get("AwayTeam", ""),
            )
            refs.append(ref)
            file_count += 1
            file_start = dt if file_start is None else min(file_start, dt)
            file_end = dt if file_end is None else max(file_end, dt)
            key = (ref.league, ref.home, ref.away, ref.dt.date())
            if key in seen_keys:
                duplicate_keys += 1
            seen_keys.add(key)
            if result_for(row) is None:
                missing_results += 1
            for column in ODDS_COLUMNS:
                if number(row, column) is None:
                    missing_odds[column] += 1
        files.append({
            "file": Path(path).name,
            "rows": file_count,
            "start": file_start.isoformat() if file_start else None,
            "end": file_end.isoformat() if file_end else None,
        })
    refs.sort(key=lambda ref: (ref.dt, ref.file_index, ref.row_index))
    audit = {
        "files": files,
        "total_matches": len(refs),
        "bad_dates": bad_dates,
        "duplicate_match_keys": duplicate_keys,
        "missing_results": missing_results,
        "missing_odds": missing_odds,
        "leagues": {},
        "seasons": {},
    }
    for ref in refs:
        audit["leagues"][ref.league] = audit["leagues"].get(ref.league, 0) + 1
        season = ref.dt.year if ref.dt.month >= 7 else ref.dt.year - 1
        label = f"{season}/{str(season + 1)[-2:]}"
        audit["seasons"][label] = audit["seasons"].get(label, 0) + 1
    return refs, audit


def load_is_matches(paths: list[str], refs: list[MatchRef]) -> list[Match]:
    selected = {ref.key: ref for ref in refs}
    matches = []
    for file_index, path in enumerate(paths):
        for row_index, row in read_csv_rows(path):
            key = (file_index, row_index)
            if key not in selected:
                continue
            ref = selected[key]
            matches.append(Match(ref=ref, row=row))
    matches.sort(key=lambda match: (match.ref.dt, match.ref.file_index, match.ref.row_index))
    if len(matches) != len(refs):
        raise ValueError(f"Loaded {len(matches)} IS matches, expected {len(refs)}")
    return matches


def fair_probabilities(row: dict) -> dict | None:
    close = {outcome: number(row, CLOSE_COLS[outcome]) for outcome in OUTCOMES}
    if any(value is None for value in close.values()):
        return None
    inverse = {outcome: 1.0 / close[outcome] for outcome in OUTCOMES}
    denominator = sum(inverse.values())
    if denominator <= 0:
        return None
    return {outcome: inverse[outcome] / denominator for outcome in OUTCOMES}


def make_bet(match: Match, hypothesis: str, outcome: str, odds: float) -> Bet | None:
    if not MIN_ODDS <= odds <= MAX_ODDS:
        return None
    result = result_for(match.row)
    if result is None:
        return None
    net = (odds - 1.0) - 0.02 if result == outcome else -1.0
    return Bet(
        match=match,
        hypothesis=hypothesis,
        outcome=outcome,
        odds=odds,
        result=result,
        net_r=net,
    )


def bets_for_match(match: Match, hypothesis: str) -> list[Bet]:
    row = match.row
    if hypothesis == "B1":
        bets = []
        for outcome in OUTCOMES:
            opening = number(row, OPEN_COLS[outcome])
            closing = number(row, CLOSE_COLS[outcome])
            average = number(row, AVG_COLS[outcome])
            if opening is None or closing is None or average is None:
                continue
            drop = (opening - closing) / opening
            if drop > 0.05:
                bet = make_bet(match, hypothesis, outcome, average)
                if bet is not None:
                    bets.append(bet)
        return bets
    if hypothesis == "B2":
        fair = fair_probabilities(row)
        if fair is None:
            return []
        bets = []
        for outcome in OUTCOMES:
            odds = number(row, MAX_COLS[outcome])
            if odds is None or not MIN_ODDS <= odds <= MAX_ODDS:
                continue
            ev = fair[outcome] * odds - 1.0
            if ev >= 0.03:
                bet = make_bet(match, hypothesis, outcome, odds)
                if bet is not None:
                    bets.append(bet)
        return bets
    opening = {outcome: number(row, OPEN_COLS[outcome]) for outcome in OUTCOMES}
    closing = {outcome: number(row, CLOSE_COLS[outcome]) for outcome in OUTCOMES}
    maximum = {outcome: number(row, MAX_COLS[outcome]) for outcome in OUTCOMES}
    if any(value is None for value in opening.values()) or any(value is None for value in closing.values()) or any(value is None for value in maximum.values()):
        return []
    favorite = min(OUTCOMES, key=lambda outcome: (opening[outcome], OUTCOMES.index(outcome)))
    drop = (opening[favorite] - closing[favorite]) / opening[favorite]
    if drop <= 0.07 or closing[favorite] >= 1.80:
        return []
    fair = fair_probabilities(row)
    if fair is None:
        return []
    candidates = []
    for outcome in OUTCOMES:
        if outcome == favorite:
            continue
        odds = maximum[outcome]
        if not MIN_ODDS <= odds <= MAX_ODDS:
            continue
        ev = fair[outcome] * odds - 1.0
        if ev > 0:
            candidates.append((ev, odds, OUTCOMES.index(outcome), outcome))
    if not candidates:
        return []
    _, _, _, outcome = max(candidates, key=lambda candidate: (candidate[0], candidate[1], -candidate[2]))
    bet = make_bet(match, hypothesis, outcome, maximum[outcome])
    return [bet] if bet is not None else []


def run_hypothesis(matches: list[Match], hypothesis: str) -> list[Bet]:
    bets = []
    for match in matches:
        bets.extend(bets_for_match(match, hypothesis))
    return bets


def max_drawdown(values: list[float]) -> float:
    equity = 0.0
    peak = 0.0
    maximum = 0.0
    for value in values:
        equity += value
        peak = max(peak, equity)
        maximum = max(maximum, peak - equity)
    return maximum


def profit_factor(values: list[float]) -> float:
    losses = -sum(value for value in values if value < 0)
    if losses == 0:
        return math.inf
    return sum(value for value in values if value > 0) / losses


def beta_continued_fraction(a: float, b: float, x: float) -> float:
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < 1.0e-300:
        d = 1.0e-300
    d = 1.0 / d
    h = d
    for m in range(1, 301):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < 1.0e-300:
            d = 1.0e-300
        c = 1.0 + aa / c
        if abs(c) < 1.0e-300:
            c = 1.0e-300
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < 1.0e-300:
            d = 1.0e-300
        c = 1.0 + aa / c
        if abs(c) < 1.0e-300:
            c = 1.0e-300
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3.0e-14:
            break
    return h


def regularized_beta(a: float, b: float, x: float) -> float:
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log1p(-x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return front * beta_continued_fraction(a, b, x) / a
    return 1.0 - front * beta_continued_fraction(b, a, 1.0 - x) / b


def student_t_p_value(t_stat: float, degrees_freedom: int) -> float:
    if not math.isfinite(t_stat) or degrees_freedom <= 0:
        return math.nan
    if t_stat == 0:
        return 1.0
    x = degrees_freedom / (degrees_freedom + t_stat * t_stat)
    return regularized_beta(degrees_freedom / 2.0, 0.5, x)


def calculate_metrics(bets: list[Bet]) -> dict:
    n = len(bets)
    matches = len({bet.match.key for bet in bets})
    if n == 0:
        return {
            "Matches": matches,
            "N": 0,
            "Wins": 0,
            "Losses": 0,
            "Win_Rate_pct": math.nan,
            "ROI_pct": math.nan,
            "Mean_Net_R": math.nan,
            "Total_Net_R": 0.0,
            "Profit_Factor": math.nan,
            "MaxDD_R": 0.0,
            "Recovery_R": math.nan,
            "t_R": math.nan,
            "p_R": math.nan,
        }
    values = [bet.net_r for bet in bets]
    wins = sum(bet.result == bet.outcome for bet in bets)
    total = sum(values)
    mean = total / n
    dd = max_drawdown(values)
    deviation = statistics.stdev(values) if n > 1 else math.nan
    t_stat = mean / (deviation / math.sqrt(n)) if deviation and math.isfinite(deviation) and deviation > 0 else math.nan
    return {
        "Matches": matches,
        "N": n,
        "Wins": wins,
        "Losses": n - wins,
        "Win_Rate_pct": 100.0 * wins / n,
        "ROI_pct": 100.0 * mean,
        "Mean_Net_R": mean,
        "Total_Net_R": total,
        "Profit_Factor": profit_factor(values),
        "MaxDD_R": dd,
        "Recovery_R": total / dd if dd > 0 else (math.inf if total > 0 else math.nan),
        "t_R": t_stat,
        "p_R": student_t_p_value(t_stat, n - 1),
    }


def registry_rows(results: dict, matches: list[Match]) -> list[dict]:
    rows = []
    years = sorted({match.ref.dt.year for match in matches})
    for hypothesis in HYPOTHESES:
        bets = results[hypothesis]
        groups = [("summary", "ALL", bets)]
        for outcome in OUTCOMES:
            groups.append(("outcome", OUTCOME_LABELS[outcome], [bet for bet in bets if bet.outcome == outcome]))
        for year in years:
            groups.append(("year", str(year), [bet for bet in bets if bet.match.ref.dt.year == year]))
        for segment, label, subset in groups:
            row = {
                "record_type": "hypothesis",
                "hypothesis": hypothesis,
                "segment": segment,
                "label": label,
            }
            row.update(calculate_metrics(subset))
            rows.append(row)
    return rows


def csv_value(value):
    if isinstance(value, float):
        if math.isnan(value):
            return "nan"
        if math.isinf(value):
            return "inf" if value > 0 else "-inf"
        return repr(value)
    return value


def write_registry(path: str, rows: list[dict]) -> None:
    fields = [
        "record_type", "hypothesis", "segment", "label", "Matches", "N", "Wins", "Losses",
        "Win_Rate_pct", "ROI_pct", "Mean_Net_R", "Total_Net_R", "Profit_Factor",
        "MaxDD_R", "Recovery_R", "t_R", "p_R",
    ]
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: csv_value(row.get(key, "")) for key in fields})


def print_metrics(label: str, values: dict) -> None:
    if values.get("N", 0) == 0:
        print(f"{label:24s} Matches={values.get('Matches', 0)} N=0")
        return
    print(
        f"{label:24s} Matches={values['Matches']:4d} N={values['N']:4d} "
        f"WR={values['Win_Rate_pct']:6.2f}% ROI={values['ROI_pct']:7.2f}% "
        f"MeanR={values['Mean_Net_R']:7.4f} TotalR={values['Total_Net_R']:8.2f} "
        f"PF={values['Profit_Factor']:6.3f} DD={values['MaxDD_R']:6.2f} "
        f"Rec={values['Recovery_R']:6.2f} t={values['t_R']:6.2f} p={values['p_R']:6.4f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="IS-only betting_v1 market hypotheses")
    parser.add_argument("--inputs", nargs="+", required=True)
    parser.add_argument("--output", default="research/betting_registry_v1.csv")
    args = parser.parse_args()
    refs, audit = scan_inputs(args.inputs)
    if not refs:
        raise ValueError("No valid match rows found")
    is_count = int(len(refs) * 0.70)
    if is_count == 0 or is_count == len(refs):
        raise ValueError("Invalid 70/30 split")
    is_refs = refs[:is_count]
    oos_refs = refs[is_count:]
    matches = load_is_matches(args.inputs, is_refs)
    results = {hypothesis: run_hypothesis(matches, hypothesis) for hypothesis in HYPOTHESES}
    rows = registry_rows(results, matches)
    write_registry(args.output, rows)
    split = {
        "total_matches": len(refs),
        "IS_matches": is_count,
        "OOS_matches_metadata_only": len(oos_refs),
        "last_IS": {
            "dt": is_refs[-1].dt.isoformat(),
            "match": is_refs[-1].home + " vs " + is_refs[-1].away,
            "source": audit["files"][is_refs[-1].file_index]["file"],
            "row": is_refs[-1].row_index,
        },
        "first_OOS": {
            "dt": oos_refs[0].dt.isoformat(),
            "match": oos_refs[0].home + " vs " + oos_refs[0].away,
            "source": audit["files"][oos_refs[0].file_index]["file"],
            "row": oos_refs[0].row_index,
        },
        "same_timestamp_tie_break": is_refs[-1].dt == oos_refs[0].dt,
        "audit": audit,
    }
    print("SPLIT_AND_AUDIT", json.dumps(split, ensure_ascii=False))
    for hypothesis in HYPOTHESES:
        print("HYPOTHESIS", hypothesis)
        for row in rows:
            if row["hypothesis"] == hypothesis:
                print_metrics(f"{row['segment']}:{row['label']}", row)
    print("REGISTRY", args.output)


if __name__ == "__main__":
    main()
