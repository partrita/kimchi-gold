import csv
from datetime import date, timedelta

import pandas as pd
import pytest

from kimchi_gold.backtest import run_backtest
from kimchi_gold.chart_generator import load_and_preprocess_gold_price_data
from kimchi_gold.outlier_analyzer import determine_if_latest_value_is_outlier


def _most_recent_friday() -> pd.Timestamp:
    today = pd.Timestamp.today().normalize()
    days_since_friday = (today.weekday() - 4) % 7
    return today - pd.Timedelta(days=days_since_friday)


def test_backtest_ignores_weekend_disparity_signal():
    dataframe = pd.DataFrame(
        {
            "date": pd.to_datetime(
                ["2024-01-04", "2024-01-05", "2024-01-06", "2024-01-08"]
            ),
            "krx_gold": [100.0, 100.0, 100.0, 100.0],
            "disparity": [0.0, 0.0, 10.0, 0.0],
        }
    )

    result = run_backtest(dataframe.copy())

    assert result is not None
    assert len(result) == 3
    assert result["date"].dt.day_of_week.tolist() == [3, 4, 0]
    assert result["position"].tolist() == [1, 1, 1]


def test_backtest_all_weekend_returns_none():
    dataframe = pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-06", "2024-01-07"]),
            "krx_gold": [100.0, 100.0],
            "disparity": [0.0, 0.0],
        }
    )

    assert run_backtest(dataframe.copy()) is None


def test_outlier_ignores_weekend_tail_value():
    last_friday = _most_recent_friday()
    weekday_dates = pd.bdate_range(end=last_friday, periods=20)
    weekend_dates = [last_friday + pd.Timedelta(days=1), last_friday + pd.Timedelta(days=2)]
    weekday_values = [-1.0, 0.0, 1.0, 0.0] * 5
    dataframe = pd.DataFrame(
        {
            "날짜": pd.to_datetime(list(weekday_dates) + weekend_dates),
            "김치프리미엄(%)": weekday_values + [99.0, 99.0],
        }
    )

    result = determine_if_latest_value_is_outlier(dataframe, "김치프리미엄(%)")

    assert result["latest_value"] == pytest.approx(weekday_values[-1])
    assert not result["is_outlier"]


def test_outlier_all_weekend_keeps_empty_contract():
    last_friday = _most_recent_friday()
    weekend_dates = [last_friday + pd.Timedelta(days=1), last_friday + pd.Timedelta(days=2)]
    dataframe = pd.DataFrame(
        {
            "날짜": pd.to_datetime(weekend_dates),
            "김치프리미엄(%)": [99.0, 99.0],
        }
    )

    result = determine_if_latest_value_is_outlier(dataframe, "김치프리미엄(%)")
    assert not result["is_outlier"]
    assert result["latest_value"] is None


def test_chart_loader_removes_weekend_index_dates(tmp_path):
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    rows = [
        (monday - timedelta(days=4), 0.1),  # Thursday
        (monday - timedelta(days=3), 0.2),  # Friday
        (monday - timedelta(days=2), 9.9),  # Saturday
        (monday - timedelta(days=1), 9.9),  # Sunday
        (monday, 0.3),  # Monday
    ]
    csv_path = tmp_path / "chart_test.csv"
    with open(csv_path, "w", encoding="utf-8", newline="") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["날짜", "김치프리미엄(%)"])
        for row_date, premium in rows:
            writer.writerow([row_date.isoformat(), premium])

    result = load_and_preprocess_gold_price_data(csv_path, 12)

    assert [d.weekday() for d in result.index] == [3, 4, 0]
    assert list(result.index) == [rows[0][0], rows[1][0], rows[4][0]]
