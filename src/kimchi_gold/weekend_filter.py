"""
주말(토요일, 일요일) 행을 제거하는 유틸리티 모듈입니다.

국내 시장은 주말에 열리지 않습니다. 주말에 수집한 행은
서로 다른 시점의 국내 가격과 국제 가격을 섞습니다.
이 모듈은 비교와 분석 전에 주말 행을 제거합니다.
"""

import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd

logger = logging.getLogger(__name__)

ASIA_SEOUL_TIME_ZONE = ZoneInfo("Asia/Seoul")


def get_current_kst_date() -> date:
    """오늘의 한국 표준시 날짜를 반환합니다."""
    return datetime.now(ASIA_SEOUL_TIME_ZONE).date()


def is_weekend_date(target_date) -> bool:
    """
    날짜가 토요일 또는 일요일인지 반환합니다.

    Args:
        target_date: date, datetime 또는 pandas Timestamp

    Returns:
        주말이면 True, 평일이면 False
    """
    return pd.Timestamp(target_date).weekday() >= 5


def remove_weekend_rows_from_dataframe(
    dataframe: pd.DataFrame, date_column_name: str = None
) -> pd.DataFrame:
    """
    데이터프레임에서 주말 행을 제거한 복사본을 반환합니다.

    Args:
        dataframe: 필터링할 데이터프레임
        date_column_name: 날짜 컬럼명. None이면 데이터프레임 인덱스를 사용합니다.

    Returns:
        주말 행이 제거된 데이터프레임 복사본. 원본 데이터프레임은 변경하지 않습니다.
    """
    if dataframe.empty:
        return dataframe.copy()

    if date_column_name is not None:
        date_values = pd.to_datetime(dataframe[date_column_name])
        weekday_values = date_values.dt.day_of_week
    else:
        date_values = pd.to_datetime(dataframe.index)
        weekday_values = date_values.day_of_week

    filtered_dataframe = dataframe[weekday_values < 5].copy()

    removed_row_count = len(dataframe) - len(filtered_dataframe)
    if removed_row_count > 0:
        logger.info(f"주말 행 {removed_row_count}개를 제거했습니다.")

    return filtered_dataframe
