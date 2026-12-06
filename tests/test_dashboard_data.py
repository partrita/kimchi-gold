import pandas as pd
import pytest

from kimchi_gold.dashboard_data import (
    compute_iqr_bounds,
    compare_strategy_to_hold,
    find_best_thresholds,
    flag_outliers,
    load_premium_data,
    recent_outlier_rows,
    recent_window,
    to_backtest_frame,
)

HEADER = [
    "날짜",
    "국내금(원/g)",
    "국제금(달러/온스)",
    "환율(원/달러)",
    "김치프리미엄(원/g)",
    "김치프리미엄(%)",
]


def _write_csv(path, premiums, start="2026-01-01", domestic=140000.0):
    dates = pd.date_range(start=start, periods=len(premiums), freq="D")
    rows = []
    for date, premium in zip(dates, premiums):
        international_krw_g = 140000.0
        rows.append(
            [
                date.strftime("%Y-%m-%d"),
                f"{domestic:.2f}",
                "3300.00",
                "1330.00",
                f"{premium / 100 * international_krw_g:.2f}",
                f"{premium:.2f}",
            ]
        )
    frame = pd.DataFrame(rows, columns=HEADER)
    frame.to_csv(path, index=False)
    return path


def _price_frame(closes, disparities=None):
    if disparities is None:
        disparities = [0.0] * len(closes)
    return pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=len(closes), freq="D"),
            "krx_gold": closes,
            "Inter_gold": [3300.0] * len(closes),
            "exchange_rate": [1330.0] * len(closes),
            "disparity_won": [0.0] * len(closes),
            "disparity": disparities,
        }
    )


def test_load_premium_data_adds_international_column(tmp_path):
    path = _write_csv(tmp_path / "log.csv", [1.0, 2.0])
    frame = load_premium_data(path)

    assert list(frame.columns)[-1] == "International_KRW_g"
    assert frame["International_KRW_g"].iloc[0] == pytest.approx(
        3300.0 / 31.1035 * 1330.0
    )
    assert frame["날짜"].is_monotonic_increasing


def test_to_backtest_frame_uses_backtest_column_names(tmp_path):
    path = _write_csv(tmp_path / "log.csv", [1.0, 2.0])
    frame = to_backtest_frame(load_premium_data(path))

    assert set(frame.columns) == {
        "date",
        "krx_gold",
        "Inter_gold",
        "exchange_rate",
        "disparity_won",
        "disparity",
    }


def test_to_backtest_frame_rejects_missing_columns():
    with pytest.raises(ValueError, match="Missing columns"):
        to_backtest_frame(pd.DataFrame({"날짜": [1]}))


def test_compute_iqr_bounds_matches_quartile_math(tmp_path):
    # Values 1..8: Q1 = 2.75, Q3 = 6.25, IQR = 3.5.
    path = _write_csv(tmp_path / "log.csv", [1, 2, 3, 4, 5, 6, 7, 8])
    frame = load_premium_data(path)
    bounds = compute_iqr_bounds(frame)

    assert bounds["count"] == 8
    assert bounds["q1"] == pytest.approx(2.75)
    assert bounds["q3"] == pytest.approx(6.25)
    assert bounds["iqr"] == pytest.approx(3.5)
    assert bounds["lower"] == pytest.approx(-2.5)
    assert bounds["upper"] == pytest.approx(11.5)
    assert bounds["latest"] == pytest.approx(8.0)


def test_compute_iqr_bounds_returns_none_for_small_window(tmp_path):
    path = _write_csv(tmp_path / "log.csv", [1, 2, 3])
    frame = load_premium_data(path)
    bounds = compute_iqr_bounds(frame)

    assert bounds["count"] == 3
    assert bounds["lower"] is None
    assert bounds["upper"] is None


def test_recent_window_filters_by_last_date(tmp_path):
    path = _write_csv(tmp_path / "log.csv", [1.0] * 40)
    frame = load_premium_data(path)

    assert len(recent_window(frame, days=10)) == 11


def test_flag_outliers_marks_high_and_low_values(tmp_path):
    premiums = [1.0] * 20 + [40.0, -40.0]
    path = _write_csv(tmp_path / "log.csv", premiums)
    frame = load_premium_data(path)
    flagged, bounds = flag_outliers(frame)

    assert bounds["lower"] is not None
    assert flagged["is_outlier"].sum() == 2
    assert flagged.iloc[-2]["bound"] == "상단"
    assert flagged.iloc[-1]["bound"] == "하단"


def test_recent_outlier_rows_returns_latest_first(tmp_path):
    premiums = [1.0] * 20 + [40.0, -40.0, 1.0]
    path = _write_csv(tmp_path / "log.csv", premiums)
    frame = load_premium_data(path)
    flagged, _ = flag_outliers(frame)

    rows = recent_outlier_rows(flagged, limit=5)

    assert list(rows["날짜"]) == sorted(rows["날짜"], reverse=True)
    assert len(rows) == 2


def test_compare_strategy_to_hold_is_equal_without_sell():
    closes = [100000, 101000, 102000, 103000, 104000]
    comparison = compare_strategy_to_hold(_price_frame(closes), 1_000_000)

    assert comparison is not None
    assert comparison["trades"] == 1
    assert comparison["strategy_final"] == pytest.approx(comparison["hold_final"])
    assert comparison["difference_pct"] == pytest.approx(0.0)


def test_compare_strategy_to_hold_sells_on_high_premium():
    closes = [100000, 101000, 102000, 103000, 104000]
    disparities = [0.0, 5.0, 0.0, 0.0, 0.0]
    comparison = compare_strategy_to_hold(
        _price_frame(closes, disparities), 1_000_000
    )

    assert comparison is not None
    assert comparison["trades"] >= 2
    assert comparison["strategy_final"] < comparison["hold_final"]


def test_find_best_thresholds_sorts_by_return_rate():
    closes = [100000, 101000, 99000, 103000, 98000, 105000, 102000, 106000]
    disparities = [0.0, -4.0, 4.0, -4.0, 4.0, -1.0, 1.0, 0.0]
    frame = _price_frame(closes, disparities)

    results = find_best_thresholds(frame, min_threshold=1.0, max_threshold=3.0, step=1.0)

    assert not results.empty
    assert results["return_rate"].is_monotonic_decreasing
    assert {"threshold", "return_rate", "total_trades"} <= set(results.columns)
