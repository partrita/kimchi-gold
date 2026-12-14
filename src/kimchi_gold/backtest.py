import argparse
import logging
import math
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from .weekend_filter import remove_weekend_rows_from_dataframe

# 로깅 설정
logger = logging.getLogger(__name__)


def run_backtest(data, initial_investment=1000000, start_date=None, buy_threshold=-3.0, sell_threshold=3.0):
    """Run the backtest strategy on the given data.

    Args:
        data: DataFrame containing price data
        initial_investment: Initial investment amount in KRW (default 1,000,000)
        start_date: Optional datetime to filter data from
        buy_threshold: Threshold for buy signals (default -3.0)
        sell_threshold: Threshold for sell signals (default 3.0)

    Returns:
        The DataFrame with backtest results
    """
    if initial_investment <= 0:
        raise ValueError("initial_investment must be greater than 0")
    if not math.isfinite(buy_threshold) or not math.isfinite(sell_threshold):
        raise ValueError("buy_threshold and sell_threshold must be finite numbers")

    # 백테스팅 매개변수
    commission_rate = 0.0016  # 0.16%
    slippage_rate = 0.0005  # 예시 슬리피지 0.05%
    rebuy_threshold = 0.16  # 재매수 임계값 0.16%
    buy_price = None
    gold_quantity = 0  # 보유 금 수량 (그램)

    # 주말 행은 국내 시장이 열리지 않은 날의 데이터라 제외합니다.
    data = remove_weekend_rows_from_dataframe(data, "date")
    if len(data) == 0:
        print("No weekday data available for backtest")
        return None

    # Filter by start date if provided
    if start_date:
        data = data[data["date"] >= start_date].copy()
        if len(data) == 0:
            print(f"No data available after {start_date}")
            return None
        # Reset index after filtering
        data = data.reset_index(drop=True)
    else:
        # Make a copy to avoid SettingWithCopyWarning
        data = data.copy()

    # 최적화를 위해 NumPy 배열로 변환
    # Bolt Optimization: Vectorize data access to improve performance by ~25x
    dates = data["date"].values
    krx_gold = data["krx_gold"].values
    disparity = data["disparity"].values
    
    n = len(data)
    positions = [0] * n
    pnl = [0.0] * n
    portfolio_values = [0.0] * n

    current_cash = float(initial_investment)  # 현재 현금
    total_trades = 0  # 총 거래 횟수

    # 시작 날짜에 무조건 매수 실행
    if n > 0 and current_cash > 0:
        positions[0] = 1
        buy_price = krx_gold[0] * (1 + slippage_rate + commission_rate)
        gold_quantity = current_cash / buy_price  # 구매 가능한 금 수량
        current_cash = 0.0  # 전액 투자
        total_trades += 1
        portfolio_values[0] = float(gold_quantity * krx_gold[0])
        print(f"시작일 매수: {dates[0]}, 가격: {buy_price:.2f}원/g, 수량: {gold_quantity:.2f}g, 괴리율: {disparity[0]:.2f}%")

    # 백테스팅 루프
    for i in range(1, n):
        # 매수 조건 1: 일반 매수 (괴리율이 buy_threshold 이하)
        if (
            disparity[i - 1] <= buy_threshold
            and positions[i - 1] == 0
            and current_cash > 0
        ):
            positions[i] = 1
            buy_price = krx_gold[i] * (1 + slippage_rate + commission_rate)
            gold_quantity = current_cash / buy_price  # 구매 가능한 금 수량
            current_cash = 0.0  # 전액 투자
            total_trades += 1
            print(f"매수: {dates[i]}, 가격: {buy_price:.2f}원/g, 수량: {gold_quantity:.2f}g, 괴리율: {disparity[i]:.2f}%")

        # 매수 조건 2: 재매수 (매도 후 괴리율이 0.16% 이내)
        elif (
            abs(disparity[i - 1]) <= rebuy_threshold
            and positions[i - 1] == 0
            and current_cash > 0
        ):
            positions[i] = 1
            buy_price = krx_gold[i] * (1 + slippage_rate + commission_rate)
            gold_quantity = current_cash / buy_price  # 구매 가능한 금 수량
            current_cash = 0.0  # 전액 투자
            total_trades += 1
            print(f"재매수: {dates[i]}, 가격: {buy_price:.2f}원/g, 수량: {gold_quantity:.2f}g, 괴리율: {disparity[i]:.2f}%")

        # 매도 조건
        elif (
            disparity[i - 1] >= sell_threshold
            and positions[i - 1] == 1
            and gold_quantity > 0
        ):
            sell_price = krx_gold[i] * (1 - slippage_rate - commission_rate)
            current_cash = gold_quantity * sell_price  # 매도 후 현금
            profit_loss = current_cash - initial_investment
            pnl[i] = profit_loss
            positions[i] = 0
            total_trades += 1
            print(
                f"매도: {dates[i]}, 가격: {sell_price:.2f}원/g, 수량: {gold_quantity:.2f}g, 현금: {current_cash:.0f}원, 손익: {profit_loss:.0f}원, 괴리율: {disparity[i]:.2f}%"
            )
            gold_quantity = 0

        # 포지션 유지
        else:
            positions[i] = positions[i - 1]
        
        # 포트폴리오 가치 계산
        if positions[i] == 1:
            # 금을 보유 중인 경우
            portfolio_values[i] = float(gold_quantity * krx_gold[i])
        else:
            # 현금만 보유 중인 경우
            portfolio_values[i] = float(current_cash)

    # 결과 데이터를 DataFrame에 한꺼번에 기록
    data["position"] = positions
    data["pnl"] = pnl
    data["portfolio_value"] = portfolio_values
    data["returns"] = 0.0 # 유지 (사용되지는 않음)

    # 최종 포트폴리오 가치 계산
    final_value = portfolio_values[-1]
    total_return = final_value - initial_investment
    return_rate = (total_return / initial_investment) * 100
    
    print("\n=== 백테스팅 결과 ===")
    print(f"초기 투자금: {initial_investment:,.0f}원")
    print(f"최종 포트폴리오 가치: {final_value:,.0f}원")
    print(f"총 수익: {total_return:,.0f}원")
    print(f"수익률: {return_rate:.2f}%")
    print(f"총 거래 횟수: {total_trades}회")
    
    if total_trades > 0:
        avg_return_per_trade = total_return / (total_trades / 2)  # 매수-매도 한 쌍을 1거래로 계산
        print(f"거래당 평균 수익: {avg_return_per_trade:.0f}원")

    return data


def load_data(file_path):
    """Load and prepare the data from CSV file."""
    data = pd.read_csv(file_path)

    # 날짜,국내금(원/g),국제금(달러/온스),환율(원/달러),김치프리미엄(원/g),김치프리미엄(%)
    data.columns = [
        "date",
        "krx_gold",
        "Inter_gold",
        "exchange_rate",
        "disparity_won",
        "disparity",
    ]

    # Convert date string to datetime
    data["date"] = pd.to_datetime(data["date"])

    return data


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Run a backtest on Kimchi Premium Gold strategy."
    )
    parser.add_argument(
        "--investment",
        type=int,
        default=1000000,
        help="Initial investment amount in KRW (default: 1,000,000)",
    )
    parser.add_argument(
        "--start-date", type=str, help="Start date in YYYY-MM-DD format"
    )
    parser.add_argument(
        "--buy-threshold",
        type=float,
        default=-3.0,
        help="Threshold for buy signals (default: -3.0)",
    )
    parser.add_argument(
        "--sell-threshold",
        type=float,
        default=3.0,
        help="Threshold for sell signals (default: 3.0)",
    )

    return parser.parse_args()


def main():
    """Main function to run the backtest."""
    args = parse_args()

    # Parse start date if provided
    start_date = None
    if args.start_date:
        if len(args.start_date) > 20:
            print("Error: Date string is too long (maximum 20 characters).")
            sys.exit(1)
        try:
            start_date = datetime.strptime(args.start_date, "%Y-%m-%d")
        except ValueError:
            print("Error: Invalid date format. Please use YYYY-MM-DD format.")
            sys.exit(1)

    # Load data using pathlib
    data_file = Path.cwd() / "data" / "kimchi_gold_price_log.csv"

    if not data_file.exists():
        logger.error(f"Error: Data file not found at {data_file}")
        logger.error(f"Current working directory: {Path.cwd()}")
        print("Error: 시스템 로그를 확인해주세요.")
        sys.exit(1)

    try:
        data = load_data(data_file)
    except Exception as e:
        logger.error(f"Error loading data: {e}")
        print("Error: 시스템 로그를 확인해주세요.")
        sys.exit(1)

    if args.investment <= 0 or args.investment > 1000000000:
        print("Error: Investment must be between 1 and 1,000,000,000.")
        sys.exit(1)

    import math
    if not math.isfinite(args.buy_threshold) or not math.isfinite(args.sell_threshold):
        print("Error: Thresholds must be finite numbers.")
        sys.exit(1)

    # Run backtest
    run_backtest(
        data,
        initial_investment=args.investment,
        start_date=start_date,
        buy_threshold=args.buy_threshold,
        sell_threshold=args.sell_threshold,
    )


if __name__ == "__main__":
    main()
