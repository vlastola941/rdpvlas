import argparse
import logging
import time

from .config import BotConfig
from .data import load_matches_csv
from .data_fetcher import TheOddsApiClient
from .notifier import send_signal
from .pipeline import backtest, scan


def run_scan(matches: list[dict], config: BotConfig):
    candidates, top = scan(matches, config)
    print(f"Candidates: {len(candidates)} | Top: {len(top)}")
    for candidate in top:
        print(
            f"{candidate.sport} | {candidate.match} | {candidate.pick} | "
            f"odds={candidate.odds:.2f} | EV={candidate.ev_pct:.2f}% | stake={candidate.stake_pct:.4f}%"
        )
    if config.enable_notifications:
        for candidate in top:
            send_signal(candidate, notify=True)
    return candidates, top


def main():
    parser = argparse.ArgumentParser(prog="betbot")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan_parser = subparsers.add_parser("scan")
    scan_parser.add_argument("--csv", required=True)

    backtest_parser = subparsers.add_parser("backtest")
    backtest_parser.add_argument("--csv", required=True)

    auto_parser = subparsers.add_parser("auto")
    auto_parser.add_argument("--csv", required=True)
    auto_parser.add_argument("--interval-min", type=int)

    api_parser = subparsers.add_parser("api-scan")
    api_parser.add_argument("--sport", action="append", required=True)

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass
    config = BotConfig.from_env()

    if args.command == "scan":
        run_scan(load_matches_csv(args.csv), config)
    elif args.command == "backtest":
        result = backtest(load_matches_csv(args.csv), config)
        print(result["metrics"])
        for record in result["records"]:
            print(record)
    elif args.command == "auto":
        interval = args.interval_min or config.check_interval_min
        while True:
            try:
                run_scan(load_matches_csv(args.csv), config)
            except Exception:
                logging.exception("Scan iteration failed")
            time.sleep(interval * 60)
    elif args.command == "api-scan":
        client = TheOddsApiClient(config.odds_api_key)
        matches = []
        for sport in args.sport:
            matches.extend(client.fetch_matches(sport, is_soccer=sport.startswith("soccer")))
        run_scan(matches, config)


if __name__ == "__main__":
    main()
