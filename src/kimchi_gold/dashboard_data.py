"""Data preparation helpers for the web dashboard reports.

The functions in this module are pure helpers. The Quarto page imports them
and shows the results. The unit tests also use them.
"""

import contextlib
import io
from pathlib import Path

import pandas as pd

from .backtest import run_backtest
from .optimal_threshold import run_optimization

TROY_OUNCE_TO_GRAM = 31.1035

# Defaults that match the command line tools.
DEFAULT_INITIAL_INVESTMENT = 1_000_000
DEFAULT_BUY_THRESHOLD = -3.0
DEFAULT_SELL_THRESHOLD = 3.0
DEFAULT_COMMISSION_RATE = 0.0016
DEFAULT_SLIPPAGE_RATE = 0.0005

PREMIUM_COLUMN = "김치프리미엄(%)"
DATE_COLUMN = "날짜"

_BACKTEST_COLUMN_MAP = {
    "날짜": "date",
    "국내금(원/g)": "krx_gold",
    "국제금(달러/온스)": "Inter_gold",
    "환율(원/달러)": "exchange_rate",
    "김치프리미엄(원/g)": "disparity_won",
    "김치프리미엄(%)": "disparity",
}


def load_premium_data(csv_path: str | Path) -> pd.DataFrame:
    """Load the price log and add the international price in KRW per gram."""
    frame = pd.read_csv(csv_path, parse_dates=[DATE_COLUMN])
    frame = frame.sort_values(DATE_COLUMN).reset_index(drop=True)
    frame["International_KRW_g"] = (
        frame["국제금(달러/온스)"] / TROY_OUNCE_TO_GRAM * frame["환율(원/달러)"]
    )
    return frame


def to_backtest_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Rename the dashboard frame to the column names of `backtest`."""
    missing = set(_BACKTEST_COLUMN_MAP) - set(frame.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    return frame[list(_BACKTEST_COLUMN_MAP)].rename(columns=_BACKTEST_COLUMN_MAP).copy()


def recent_window(
    frame: pd.DataFrame, days: int = 365, date_column: str = DATE_COLUMN
) -> pd.DataFrame:
    """Return the rows inside the last `days` days of the frame."""
    if frame.empty:
        return frame.copy()
    cutoff = frame[date_column].max() - pd.Timedelta(days=days)
    return frame.loc[frame[date_column] >= cutoff].copy()


def compute_iqr_bounds(
    frame: pd.DataFrame,
    column: str = PREMIUM_COLUMN,
    days: int = 365,
    multiplier: float = 1.5,
) -> dict:
    """Calculate the IQR limits of the premium in the last `days` days.

    Returns a dict with q1, q3, iqr, lower, upper, latest, and count.
    The number values are None when the window has less than 4 values.
    """
    window = recent_window(frame, days)
    series = window[column].dropna()

    empty_result = {
        "count": int(len(series)),
        "q1": None,
        "q3": None,
        "iqr": None,
        "lower": None,
        "upper": None,
        "latest": float(series.iloc[-1]) if len(series) else None,
    }
    if len(series) < 4:
        return empty_result

    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return {
        "count": int(len(series)),
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
        "lower": q1 - multiplier * iqr,
        "upper": q3 + multiplier * iqr,
        "latest": float(series.iloc[-1]),
    }


def flag_outliers(
    frame: pd.DataFrame,
    column: str = PREMIUM_COLUMN,
    days: int = 365,
    multiplier: float = 1.5,
) -> tuple[pd.DataFrame, dict]:
    """Add outlier flags to the frame and return it with the IQR bounds.

    The flags use the IQR limits of the last `days` days. Rows outside the
    limits get `is_outlier = True` and `bound` is "상단" or "하단".
    """
    bounds = compute_iqr_bounds(frame, column, days, multiplier)
    flagged = frame.copy()
    flagged["is_outlier"] = False
    flagged["bound"] = pd.NA
    flagged["bound_value"] = pd.NA

    if bounds["lower"] is None or bounds["upper"] is None:
        return flagged, bounds

    below = flagged[column] < bounds["lower"]
    above = flagged[column] > bounds["upper"]
    flagged["is_outlier"] = below | above
    flagged.loc[below, "bound"] = "하단"
    flagged.loc[below, "bound_value"] = bounds["lower"]
    flagged.loc[above, "bound"] = "상단"
    flagged.loc[above, "bound_value"] = bounds["upper"]
    return flagged, bounds


def recent_outlier_rows(
    flagged_frame: pd.DataFrame, limit: int = 10, days: int = 365
) -> pd.DataFrame:
    """Return the most recent outlier rows inside the last `days` days."""
    window = recent_window(flagged_frame, days)
    outliers = window.loc[window["is_outlier"]].copy()
    outliers = outliers.sort_values(DATE_COLUMN, ascending=False)
    return outliers.head(limit)


def run_backtest_quietly(
    price_frame: pd.DataFrame,
    initial_investment: float = DEFAULT_INITIAL_INVESTMENT,
    buy_threshold: float = DEFAULT_BUY_THRESHOLD,
    sell_threshold: float = DEFAULT_SELL_THRESHOLD,
) -> pd.DataFrame | None:
    """Run the backtest and suppress its trade log prints."""
    with contextlib.redirect_stdout(io.StringIO()):
        return run_backtest(
            price_frame.copy(),
            initial_investment=initial_investment,
            buy_threshold=buy_threshold,
            sell_threshold=sell_threshold,
        )


def compare_strategy_to_hold(
    price_frame: pd.DataFrame,
    initial_investment: float = DEFAULT_INITIAL_INVESTMENT,
    buy_threshold: float = DEFAULT_BUY_THRESHOLD,
    sell_threshold: float = DEFAULT_SELL_THRESHOLD,
    commission_rate: float = DEFAULT_COMMISSION_RATE,
    slippage_rate: float = DEFAULT_SLIPPAGE_RATE,
) -> dict | None:
    """Compare the threshold strategy with a simple buy-and-hold position.

    Both sides pay the same buy cost (commission + slippage). The strategy
    also pays the cost when it sells. The function returns None when the
    frame has no usable rows.
    """
    result = run_backtest_quietly(
        price_frame, initial_investment, buy_threshold, sell_threshold
    )
    if result is None or result.empty:
        return None

    buy_cost_rate = commission_rate + slippage_rate
    first_price = float(result["krx_gold"].iloc[0])
    last_price = float(result["krx_gold"].iloc[-1])
    if first_price <= 0:
        return None

    hold_units = initial_investment / (first_price * (1 + buy_cost_rate))
    hold_final = hold_units * last_price
    strategy_final = float(result["portfolio_value"].iloc[-1])

    positions = result["position"]
    position_changes = positions.fillna(0) != positions.shift(1).fillna(0)
    return {
        "start_date": result["date"].iloc[0],
        "end_date": result["date"].iloc[-1],
        "days": int(len(result)),
        "initial_investment": float(initial_investment),
        "strategy_final": strategy_final,
        "strategy_return_pct": (strategy_final / initial_investment - 1) * 100,
        "hold_final": float(hold_final),
        "hold_return_pct": (hold_final / initial_investment - 1) * 100,
        "difference_pct": (strategy_final - hold_final) / initial_investment * 100,
        "trades": int(position_changes.sum()),
        "buy_threshold": buy_threshold,
        "sell_threshold": sell_threshold,
    }


def find_best_thresholds(
    price_frame: pd.DataFrame,
    initial_investment: float = DEFAULT_INITIAL_INVESTMENT,
    min_threshold: float = 0.5,
    max_threshold: float = 5.0,
    step: float = 0.5,
) -> pd.DataFrame:
    """Run a threshold scan and return the rows sorted by return rate."""
    with contextlib.redirect_stdout(io.StringIO()):
        results = run_optimization(
            price_frame.copy(),
            initial_investment=initial_investment,
            threshold_min=min_threshold,
            threshold_max=max_threshold,
            threshold_step=step,
        )
    if results is None or results.empty:
        return pd.DataFrame()
    return results.sort_values("return_rate", ascending=False).reset_index(drop=True)
