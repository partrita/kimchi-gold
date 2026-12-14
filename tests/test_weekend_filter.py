import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd

from kimchi_gold.weekend_filter import (
    get_current_kst_date,
    is_weekend_date,
    remove_weekend_rows_from_dataframe,
)

THURSDAY = date(2024, 1, 4)
FRIDAY = date(2024, 1, 5)
SATURDAY = date(2024, 1, 6)
SUNDAY = date(2024, 1, 7)
MONDAY = date(2024, 1, 8)


def test_is_weekend_date_weekday_matrix():
    assert not is_weekend_date(THURSDAY)
    assert not is_weekend_date(FRIDAY)
    assert is_weekend_date(SATURDAY)
    assert is_weekend_date(SUNDAY)
    assert not is_weekend_date(MONDAY)


def test_is_weekend_date_accepts_datetime():
    assert is_weekend_date(datetime(2024, 1, 6, 12, 0))
    assert not is_weekend_date(datetime(2024, 1, 8, 12, 0))


def test_get_current_kst_date_returns_kst_today():
    expected = datetime.now(ZoneInfo("Asia/Seoul")).date()
    assert get_current_kst_date() == expected


def test_remove_weekend_rows_column_mode_keeps_weekdays_in_order():
    dataframe = pd.DataFrame(
        {
            "날짜": pd.to_datetime([THURSDAY, FRIDAY, SATURDAY, SUNDAY, MONDAY]),
            "값": [1, 2, 3, 4, 5],
        }
    )

    result = remove_weekend_rows_from_dataframe(dataframe, "날짜")

    assert result["값"].tolist() == [1, 2, 5]
    assert len(dataframe) == 5


def test_remove_weekend_rows_index_mode_keeps_weekdays():
    dataframe = pd.DataFrame(
        {"값": [1, 2, 3, 4, 5]},
        index=pd.to_datetime([THURSDAY, FRIDAY, SATURDAY, SUNDAY, MONDAY]),
    )

    result = remove_weekend_rows_from_dataframe(dataframe)

    assert result["값"].tolist() == [1, 2, 5]


def test_remove_weekend_rows_object_date_index_mode():
    dataframe = pd.DataFrame(
        {"값": [1, 2, 3]},
        index=pd.Index([FRIDAY, SATURDAY, MONDAY]),
    )

    result = remove_weekend_rows_from_dataframe(dataframe)

    assert result["값"].tolist() == [1, 3]


def test_remove_weekend_rows_all_weekend_returns_empty():
    dataframe = pd.DataFrame(
        {
            "날짜": pd.to_datetime([SATURDAY, SUNDAY]),
            "값": [3, 4],
        }
    )

    result = remove_weekend_rows_from_dataframe(dataframe, "날짜")

    assert result.empty
    assert list(result.columns) == ["날짜", "값"]


def test_remove_weekend_rows_empty_input_returns_empty():
    dataframe = pd.DataFrame({"날짜": pd.to_datetime([]), "값": []})

    result = remove_weekend_rows_from_dataframe(dataframe, "날짜")

    assert result.empty


def test_remove_weekend_rows_logs_removed_count(caplog):
    dataframe = pd.DataFrame(
        {
            "날짜": pd.to_datetime([FRIDAY, SATURDAY, SUNDAY]),
            "값": [2, 3, 4],
        }
    )

    with caplog.at_level(logging.INFO, logger="kimchi_gold.weekend_filter"):
        remove_weekend_rows_from_dataframe(dataframe, "날짜")

    assert "주말 행 2개" in caplog.text
