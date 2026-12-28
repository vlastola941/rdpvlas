"""IS-only betting_v1 Stage 2 fixed 12-configuration grid.

At most one flat-1R bet is placed per match. B1_Steam selects the qualifying
outcome with the largest Pinnacle open-to-close drop and uses Avg odds with a
0.02 win penalty. B2_PinValue selects maximum EV against closing Pinnacle fair
probabilities with Max odds and a 0.03 win penalty. B2_AvgValue instead builds
fair probabilities from AvgH/AvgD/AvgA without Pinnacle columns, requires EV
>= 0.04 and also uses Max odds with a 0.03 win penalty. ALL includes H/D/A;
NO_DRAW includes only H/A. WIDE is 1.40-4.50 and CORE is 1.50-3.20. Every
configuration and every IS year is retained, with eligible_N=yes only when
N >= 300. Existing Stage 1 rows are preserved and Stage 2 rows are rewritten
idempotently. OOS rows are never loaded for signals or metrics.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path

import betting_v1 as base

MODELS = ("B1_Steam", "B2_PinValue", "B2_AvgValue")
OUTCOME_FILTERS = ("ALL", "NO_DRAW")
ODDS_RANGES = {"WIDE": (1.40, 4.50), "CORE": (1.50, 3.20)}
YEARS = ("2021", "2022", "2023", "2024", "2025-IS")
MIN_N = 300
METADATA_FIELDS = ("config_id", "outcome_filter", "odds_range", "eligible_N", "win_penalty")
DEFAULT_FIELDS = [
    "record_type", "hypothesis", "segment", "label", "Matches", "N", "Wins", "Losses",
    "Win_Rate_pct", "ROI_pct", "Mean_Net_R", "Total_Net_R", "Profit_Factor",
    "MaxDD_R", "Recovery_R", "t_R", "p_R",
]


def all_configs() -> list[dict]:
    configs = []
    for model in MODELS:
        for outcome_filter in OUTCOME_FILTERS:
            for odds_range, (minimum, maximum) in ODDS_RANGES.items():
                configs.append({
                    "model": model,
                    "outcome_filter": outcome_filter,
                    "odds_range": odds_range,
                    "config_id": f"{model}_{outcome_filter}_{odds_range}",
                    "min_odds": minimum,
                    "max_odds": maximum,
                    "win_penalty": 0.02 if model == "B1_Steam" else 0.03,
                })
    return configs


def allowed_outcomes(config: dict) -> tuple:
    return base.OUTCOMES if config["outcome_filter"] == "ALL" else ("H", "A")


def in_range(odds: float, config: dict) -> bool:
    return config["min_odds"] <= odds <= config["max_odds"]


def make_bet(match: base.Match, config: dict, outcome: str, odds: float) -> base.Bet | None:
    result = base.result_for(match.row)
    if result is None:
        return None
    net = (odds - 1.0) - config["win_penalty"] if result == outcome else -1.0
    return base.Bet(
        match=match,
        hypothesis=config["model"],
        outcome=outcome,
        odds=odds,
        result=result,
        net_r=net,
    )


def select_steam(match: base.Match, config: dict) -> base.Bet | None:
    candidates = []
    for outcome in allowed_outcomes(config):
        opening = base.number(match.row, base.OPEN_COLS[outcome])
        closing = base.number(match.row, base.CLOSE_COLS[outcome])
        average = base.number(match.row, base.AVG_COLS[outcome])
        if opening is None or closing is None or average is None or not in_range(average, config):
            continue
        drop = (opening - closing) / opening
        if drop > 0.05:
            candidates.append((drop, base.OUTCOMES.index(outcome), outcome, average))
    if not candidates:
        return None
    _, _, outcome, odds = max(candidates, key=lambda candidate: (candidate[0], -candidate[1]))
    return make_bet(match, config, outcome, odds)


def average_fair_probabilities(row: dict) -> dict | None:
    average = {outcome: base.number(row, base.AVG_COLS[outcome]) for outcome in base.OUTCOMES}
    if any(value is None for value in average.values()):
        return None
    inverse = {outcome: 1.0 / average[outcome] for outcome in base.OUTCOMES}
    denominator = sum(inverse.values())
    if denominator <= 0:
        return None
    return {outcome: inverse[outcome] / denominator for outcome in base.OUTCOMES}


def select_value(match: base.Match, config: dict) -> base.Bet | None:
    if config["model"] == "B2_PinValue":
        fair = base.fair_probabilities(match.row)
        threshold = 0.03
    else:
        fair = average_fair_probabilities(match.row)
        threshold = 0.04
    if fair is None:
        return None
    candidates = []
    for outcome in allowed_outcomes(config):
        odds = base.number(match.row, base.MAX_COLS[outcome])
        if odds is None or not in_range(odds, config):
            continue
        ev = fair[outcome] * odds - 1.0
        if ev >= threshold:
            candidates.append((ev, odds, base.OUTCOMES.index(outcome), outcome))
    if not candidates:
        return None
    _, _, _, outcome = max(candidates, key=lambda candidate: (candidate[0], candidate[1], -candidate[2]))
    odds = base.number(match.row, base.MAX_COLS[outcome])
    return make_bet(match, config, outcome, odds)


def select_bet(match: base.Match, config: dict) -> base.Bet | None:
    if config["model"] == "B1_Steam":
        return select_steam(match, config)
    return select_value(match, config)


def run_config(matches: list[base.Match], config: dict) -> list[base.Bet]:
    bets = []
    for match in matches:
        bet = select_bet(match, config)
        if bet is not None:
            bets.append(bet)
    return bets


def year_label(dt: datetime) -> str:
    return "2025-IS" if dt.year == 2025 else str(dt.year)


def make_rows(configs: list[dict], results: dict) -> list[dict]:
    rows = []
    for config in configs:
        identifier = config["config_id"]
        bets = results[identifier]
        summary = base.calculate_metrics(bets)
        eligible = "yes" if summary["N"] >= MIN_N else "no"
        metadata = {
            "config_id": identifier,
            "outcome_filter": config["outcome_filter"],
            "odds_range": config["odds_range"],
            "eligible_N": eligible,
            "win_penalty": config["win_penalty"],
        }
        rows.append({
            "record_type": "stage2",
            "hypothesis": config["model"],
            "segment": "summary",
            "label": identifier,
            **metadata,
            **summary,
        })
        for year in YEARS:
            subset = [bet for bet in bets if year_label(bet.match.ref.dt) == year]
            rows.append({
                "record_type": "stage2",
                "hypothesis": config["model"],
                "segment": "year",
                "label": year,
                **metadata,
                **base.calculate_metrics(subset),
            })
    return rows


def read_existing_registry(path: str) -> tuple[list[dict], list[str]]:
    output = Path(path)
    if not output.exists():
        return [], list(DEFAULT_FIELDS)
    with output.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or DEFAULT_FIELDS)
        rows = [row for row in reader if row.get("record_type") != "stage2"]
    return rows, fields


def write_registry(path: str, existing_rows: list[dict], existing_fields: list[str], stage2_rows: list[dict]) -> None:
    fields = list(existing_fields)
    for field in METADATA_FIELDS:
        if field not in fields:
            fields.append(field)
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        for row in existing_rows + stage2_rows:
            writer.writerow({key: base.csv_value(row.get(key, "")) for key in fields})


def print_summary(row: dict) -> None:
    if row["N"] == 0:
        print(f"{row['config_id']:34s} N=0 eligible={row['eligible_N']}")
        return
    print(
        f"{row['config_id']:34s} N={row['N']:4d} eligible={row['eligible_N']:3s} "
        f"WR={row['Win_Rate_pct']:6.2f}% ROI={row['ROI_pct']:7.2f}% "
        f"TotalR={row['Total_Net_R']:8.2f} PF={row['Profit_Factor']:6.3f} "
        f"DD={row['MaxDD_R']:6.2f} Rec={row['Recovery_R']:6.2f} "
        f"t={row['t_R']:6.2f} p={row['p_R']:6.4f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="IS-only betting_v1 Stage 2 fixed grid")
    parser.add_argument("--inputs", nargs="+", required=True)
    parser.add_argument("--output", default="research/betting_registry_v1.csv")
    args = parser.parse_args()
    refs, audit = base.scan_inputs(args.inputs)
    if len(refs) != 2060:
        raise ValueError(f"Expected 2060 matches, got {len(refs)}")
    is_count = int(len(refs) * 0.70)
    if is_count != 1442:
        raise ValueError(f"Expected 1442 IS matches, got {is_count}")
    is_refs = refs[:is_count]
    oos_refs = refs[is_count:]
    if is_refs[-1].dt != datetime(2025, 4, 5, 15, 0) or oos_refs[0].dt != is_refs[-1].dt:
        raise ValueError("IS cutoff does not match the approved Stage 2 boundary")
    matches = base.load_is_matches(args.inputs, is_refs)
    configs = all_configs()
    results = {config["config_id"]: run_config(matches, config) for config in configs}
    stage2_rows = make_rows(configs, results)
    existing_rows, existing_fields = read_existing_registry(args.output)
    write_registry(args.output, existing_rows, existing_fields, stage2_rows)
    print("SPLIT", json.dumps({
        "total_matches": len(refs),
        "IS_matches": is_count,
        "OOS_matches_metadata_only": len(oos_refs),
        "last_IS": is_refs[-1].dt.isoformat(),
        "first_OOS": oos_refs[0].dt.isoformat(),
        "same_timestamp_tie_break": is_refs[-1].dt == oos_refs[0].dt,
        "missing_odds": audit["missing_odds"],
    }, ensure_ascii=False))
    print("CONFIGURATIONS", len(configs))
    for config in configs:
        identifier = config["config_id"]
        summary = next(row for row in stage2_rows if row["segment"] == "summary" and row["config_id"] == identifier)
        print_summary(summary)
    print("STAGE2_ROWS", len(stage2_rows))
    print("REGISTRY", args.output)


if __name__ == "__main__":
    main()
