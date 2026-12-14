import csv
from unittest.mock import patch

from kimchi_gold.data_collector import (
    collect_and_save_current_gold_market_data,
    collect_data,
    is_today_logged,
    write_to_csv,
)
from kimchi_gold.weekend_filter import get_current_kst_date

# 테스트 데이터
MOCK_DOMESTIC_PRICE = 150000.00
MOCK_INTERNATIONAL_PRICE = 3345.00
MOCK_USD_KRW = 1399.00
MOCK_INTERNATIONAL_KRW_PER_G = (MOCK_INTERNATIONAL_PRICE * MOCK_USD_KRW) / 31.1035
MOCK_DIFFERENCE = MOCK_DOMESTIC_PRICE - MOCK_INTERNATIONAL_KRW_PER_G
MOCK_PREMIUM_PERCENT = (MOCK_DIFFERENCE / MOCK_INTERNATIONAL_KRW_PER_G) * 100
MOCK_TODAY_STR = get_current_kst_date().isoformat()
MOCK_CSV_HEADER = [
    "날짜",
    "국내금(원/g)",
    "국제금(달러/온스)",
    "환율(원/달러)",
    "김치프리미엄(원/g)",
    "김치프리미엄(%)",
]
MOCK_CSV_ROW = [
    MOCK_TODAY_STR,
    f"{MOCK_DOMESTIC_PRICE:.2f}",
    f"{MOCK_INTERNATIONAL_PRICE:.2f}",
    f"{MOCK_USD_KRW:.2f}",
    f"{MOCK_DIFFERENCE:.2f}",
    f"{MOCK_PREMIUM_PERCENT:.2f}",
]


@patch("kimchi_gold.data_collector.validate_safe_path", side_effect=lambda x: x)
def test_is_today_logged_new_file(mock_validate, tmp_path):
    filepath = tmp_path / "test.csv"
    assert not is_today_logged(filepath)


@patch("kimchi_gold.data_collector.validate_safe_path", side_effect=lambda x: x)
def test_is_today_logged_not_logged(mock_validate, tmp_path):
    filepath = tmp_path / "test.csv"
    with open(filepath, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["날짜", "값"])
        writer.writerow(["2025-05-09", "100"])
    assert not is_today_logged(filepath)


@patch("kimchi_gold.data_collector.validate_safe_path", side_effect=lambda x: x)
def test_is_today_logged_logged(mock_validate, tmp_path):
    filepath = tmp_path / "test.csv"
    with open(filepath, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["날짜", "값"])
        writer.writerow([MOCK_TODAY_STR, "200"])
    assert is_today_logged(filepath)


@patch("kimchi_gold.data_collector.validate_safe_path", side_effect=lambda x: x)
def test_write_to_csv_new_file(mock_validate, tmp_path):
    filepath = tmp_path / "new_test.csv"
    write_to_csv(MOCK_CSV_ROW, filepath)
    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        data = next(reader)
        assert header == MOCK_CSV_HEADER
        assert data == MOCK_CSV_ROW


@patch("kimchi_gold.data_collector.validate_safe_path", side_effect=lambda x: x)
def test_write_to_csv_existing_file(mock_validate, tmp_path):
    filepath = tmp_path / "existing_test.csv"
    with open(filepath, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(MOCK_CSV_HEADER)
        writer.writerow(
            ["2025-05-09", "100.00", "1900.00", "1340.00", "10000.00", "1.00"]
        )

    write_to_csv(MOCK_CSV_ROW, filepath)

    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        next(reader)  # 기존 row1, 사용하지 않으므로 그냥 넘김
        row2 = next(reader)
        assert header == MOCK_CSV_HEADER
        assert row2 == MOCK_CSV_ROW


@patch("kimchi_gold.data_collector.check_if_date_already_logged", return_value=True)
def test_collect_data_already_logged(mock_logged, capsys):
    collect_data()
    captured = capsys.readouterr()
    assert "오늘 데이터가 이미 존재합니다. 수집을 중단합니다." in captured.out
    # collect_data() calls check_if_date_already_logged twice: once in collect_and_save_current_gold_market_data and once directly
    assert mock_logged.call_count == 2


@patch("kimchi_gold.data_collector.is_weekend_date", return_value=False)
@patch(
    "kimchi_gold.data_collector.fetch_current_gold_market_data",
    side_effect=ValueError("API Error"),
)
@patch("kimchi_gold.data_collector.check_if_date_already_logged", return_value=False)
def test_collect_data_failure(mock_logged, mock_premium, mock_weekend, capsys):
    collect_data()
    captured = capsys.readouterr()
    assert "수집 실패" in captured.out
    mock_logged.assert_called_once()
    mock_premium.assert_called_once()


@patch("kimchi_gold.data_collector.fetch_current_gold_market_data")
@patch("kimchi_gold.data_collector.is_weekend_date", return_value=True)
@patch("kimchi_gold.data_collector.check_if_date_already_logged", return_value=False)
def test_collect_data_weekend_skip(mock_logged, mock_weekend, mock_fetch):
    assert collect_and_save_current_gold_market_data() is True
    mock_fetch.assert_not_called()
