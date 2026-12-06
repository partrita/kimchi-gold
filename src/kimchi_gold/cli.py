"""One command line entry point for the kimchi-gold tools.

Usage:
    kimchi-gold check
    kimchi-gold collect [--force]
    kimchi-gold backtest [options]
    kimchi-gold optimal [options]
    kimchi-gold outlier [options]

The old console scripts (`check`, `backtest`, `optimal_threshold`) still work.
This module only adds a single command with subcommands.
"""

import argparse
import json
import logging
import math
import sys
from datetime import datetime
from pathlib import Path

from . import __version__
from .backtest import load_data, run_backtest
from .data_collector import collect_and_save_current_gold_market_data
from .optimal_threshold import display_results, run_optimization
from .outlier_analyzer import perform_kimchi_premium_outlier_analysis
from .price_fetcher import fetch_current_gold_market_data, print_formatted_gold_price

logger = logging.getLogger(__name__)

MAX_INVESTMENT = 1_000_000_000
MAX_START_DATE_LENGTH = 20
MAX_OPTIMIZATION_STEPS = 10_000


class CommandError(Exception):
    """Raised when the user input is invalid or the command cannot run."""


def _default_data_file() -> Path:
    """Return the default price log path for the current directory."""
    return Path.cwd() / "data" / "kimchi_gold_price_log.csv"


def _resolve_data_file(value: str | None) -> Path:
    path = Path(value) if value else _default_data_file()
    if not path.exists():
        raise CommandError(f"Data file not found: {path}")
    return path


def _parse_start_date(value: str | None) -> datetime | None:
    if not value:
        return None
    if len(value) > MAX_START_DATE_LENGTH:
        raise CommandError("Date string is too long (maximum 20 characters).")
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError as error:
        raise CommandError("Invalid date format. Use YYYY-MM-DD.") from error


def _validate_investment(value: int) -> None:
    if value <= 0 or value > MAX_INVESTMENT:
        raise CommandError("Investment must be between 1 and 1,000,000,000.")


def _validate_thresholds(*values: float) -> None:
    if not all(math.isfinite(value) for value in values):
        raise CommandError("Thresholds must be finite numbers.")


def _run_check(args: argparse.Namespace) -> int:
    data = fetch_current_gold_market_data()
    print_formatted_gold_price(data)
    return 0


def _run_collect(args: argparse.Namespace) -> int:
    success = collect_and_save_current_gold_market_data(
        skip_if_data_already_exists=not args.force
    )
    if success:
        print("금 가격 데이터 수집이 완료되었습니다.")
        return 0
    print("금 가격 데이터 수집에 실패했습니다.")
    return 1


def _run_backtest(args: argparse.Namespace) -> int:
    _validate_investment(args.investment)
    _validate_thresholds(args.buy_threshold, args.sell_threshold)
    start_date = _parse_start_date(args.start_date)
    data_file = _resolve_data_file(args.data)

    data = load_data(data_file)
    result = run_backtest(
        data,
        initial_investment=args.investment,
        start_date=start_date,
        buy_threshold=args.buy_threshold,
        sell_threshold=args.sell_threshold,
    )
    return 0 if result is not None else 1


def _run_optimal(args: argparse.Namespace) -> int:
    _validate_investment(args.investment)
    _validate_thresholds(
        args.min_threshold,
        args.max_threshold,
        args.step,
    )
    if args.step <= 0:
        raise CommandError("Step size must be greater than 0.")
    if args.min_threshold > args.max_threshold:
        raise CommandError("Minimum threshold cannot be greater than maximum threshold.")

    total_steps = (args.max_threshold - args.min_threshold) / args.step
    if total_steps > MAX_OPTIMIZATION_STEPS:
        raise CommandError(
            "Too many test iterations. Increase the step size or narrow the range."
        )

    start_date = _parse_start_date(args.start_date)
    data_file = _resolve_data_file(args.data)
    data = load_data(data_file)

    results = run_optimization(
        data,
        initial_investment=args.investment,
        start_date=start_date,
        threshold_min=args.min_threshold,
        threshold_max=args.max_threshold,
        threshold_step=args.step,
    )
    display_results(results)
    return 0


def _run_outlier(args: argparse.Namespace) -> int:
    if args.days < 4:
        raise CommandError("--days must be 4 or more.")
    if args.multiplier <= 0 or not math.isfinite(args.multiplier):
        raise CommandError("--multiplier must be a positive finite number.")

    data_file = _resolve_data_file(args.data)
    result = perform_kimchi_premium_outlier_analysis(
        data_csv_file_path=data_file,
        analysis_column_name=args.column,
        historical_analysis_days=args.days,
        statistical_threshold_multiplier=args.multiplier,
    )

    if result is None:
        print("오류: 데이터를 분석할 수 없습니다.")
        return 1
    if not isinstance(result, dict):
        print("분석에 필요한 데이터가 부족합니다.")
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=_json_default))
        return 0

    if result["latest_value"] is None:
        print("분석에 필요한 데이터가 부족합니다.")
        return 1

    latest_value = result["latest_value"]
    print(f"김치 프리미엄: {latest_value:+.2f}%")
    print(
        f"정상 범위: {result['lower_bound']:+.2f}% ~ {result['upper_bound']:+.2f}%"
    )
    print(f"판단: {'이상치' if result['is_outlier'] else '정상 범위'}")
    return 0


def _json_default(value):
    """Convert numpy scalars for JSON output."""
    if hasattr(value, "item"):
        return value.item()
    return str(value)


def _add_data_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--data",
        default=None,
        help="CSV file path (default: ./data/kimchi_gold_price_log.csv)",
    )


def _add_investment_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--investment",
        type=int,
        default=1_000_000,
        help="Initial investment in KRW (default: 1,000,000)",
    )


def _add_start_date_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--start-date",
        default=None,
        help="Start date in YYYY-MM-DD format",
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the `kimchi-gold` command."""
    parser = argparse.ArgumentParser(
        prog="kimchi-gold",
        description="Collect and analyze the Korean gold premium.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Show INFO level log messages.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser(
        "check", help="Print the current gold price and premium."
    )
    check_parser.set_defaults(handler=_run_check)

    collect_parser = subparsers.add_parser(
        "collect", help="Collect today's price and append it to the CSV log."
    )
    collect_parser.add_argument(
        "--force",
        action="store_true",
        help="Collect again even when today's row already exists.",
    )
    collect_parser.set_defaults(handler=_run_collect)

    backtest_parser = subparsers.add_parser(
        "backtest", help="Run the threshold backtest."
    )
    _add_data_option(backtest_parser)
    _add_investment_option(backtest_parser)
    _add_start_date_option(backtest_parser)
    backtest_parser.add_argument(
        "--buy-threshold", type=float, default=-3.0, help="Buy threshold (default: -3.0)"
    )
    backtest_parser.add_argument(
        "--sell-threshold", type=float, default=3.0, help="Sell threshold (default: 3.0)"
    )
    backtest_parser.set_defaults(handler=_run_backtest)

    optimal_parser = subparsers.add_parser(
        "optimal", help="Scan threshold pairs and show the best return."
    )
    _add_data_option(optimal_parser)
    _add_investment_option(optimal_parser)
    _add_start_date_option(optimal_parser)
    optimal_parser.add_argument(
        "--min-threshold", type=float, default=0.5, help="Minimum threshold (default: 0.5)"
    )
    optimal_parser.add_argument(
        "--max-threshold", type=float, default=5.0, help="Maximum threshold (default: 5.0)"
    )
    optimal_parser.add_argument(
        "--step", type=float, default=0.5, help="Step size (default: 0.5)"
    )
    optimal_parser.set_defaults(handler=_run_optimal)

    outlier_parser = subparsers.add_parser(
        "outlier", help="Check if the latest premium is an IQR outlier."
    )
    _add_data_option(outlier_parser)
    outlier_parser.add_argument(
        "--column", default="김치프리미엄(%)", help="Column to analyze."
    )
    outlier_parser.add_argument(
        "--days", type=int, default=365, help="Lookback window in days (default: 365)"
    )
    outlier_parser.add_argument(
        "--multiplier", type=float, default=1.5, help="IQR multiplier (default: 1.5)"
    )
    outlier_parser.add_argument(
        "--json", action="store_true", help="Print the result as JSON."
    )
    outlier_parser.set_defaults(handler=_run_outlier)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the requested subcommand and return an exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    try:
        return args.handler(args)
    except CommandError as error:
        print(f"Error: {error}")
        return 2
    except Exception as error:
        logger.error(f"Unexpected error: {error}")
        print("Error: 시스템 로그를 확인해주세요.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
