import csv
import logging
from datetime import datetime, timezone
from pathlib import Path


def send_signal(candidate, log_file: str = "signals.csv", notify: bool = False):
    path = Path(log_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    with open(path, mode="a", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter=";")
        if not exists:
            writer.writerow(["Time_UTC", "Sport", "Match", "Pick", "Odds", "EV_Pct", "Stake_Pct", "Reason"])
        writer.writerow(
            [
                datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                candidate.sport,
                candidate.match,
                candidate.pick,
                candidate.odds,
                round(candidate.ev_pct, 2),
                round(candidate.stake_pct, 4),
                candidate.reason,
            ]
        )
    if notify:
        logging.info(
            "SIGNAL %s | %s | %s | odds=%.2f | EV=%.2f%% | stake=%.4f%%",
            candidate.sport,
            candidate.match,
            candidate.pick,
            candidate.odds,
            candidate.ev_pct,
            candidate.stake_pct,
        )
