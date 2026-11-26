"""Unit test thuần Python cho `validate_transactions` và `InvalidEngineInputError`."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

import pandas as pd
import pytest

from apps.finance.engines.base_analyzer import BaseFinancialAnalyzer
from apps.finance.engines.contracts import AnalysisResult, AnalysisStatus, EngineMeta, VN_TZ
from apps.finance.engines.exceptions import InvalidEngineInputError
from apps.finance.engines.validation import validate_transactions


@dataclass(frozen=True, slots=True)
class _ValidatedDateResult(AnalysisResult):
    local_dates: tuple[date, ...]


class _TimezoneEchoAnalyzer(BaseFinancialAnalyzer[_ValidatedDateResult]):
    name = "tz_echo"
    version = "1.0.0"

    def preprocess(self, df: pd.DataFrame) -> pd.DataFrame:
        return df

    def has_enough_data(self, df: pd.DataFrame) -> bool:
        return len(df) > 0

    def insufficient_result(self, df: pd.DataFrame) -> _ValidatedDateResult:
        return _ValidatedDateResult(
            status=AnalysisStatus.INSUFFICIENT_DATA,
            meta=EngineMeta(
                engine=self.name,
                version=self.version,
                method="echo",
                params={},
                reference_date=self.reference_date,
                window_start=None,
                window_end=None,
                n_input_rows=0,
                warnings=self.get_validation_warnings(df),
            ),
            local_dates=(),
        )

    def compute(self, df: pd.DataFrame) -> _ValidatedDateResult:
        dates = tuple(ts.date() for ts in df["transaction_date"])
        return _ValidatedDateResult(
            status=AnalysisStatus.OK,
            meta=EngineMeta(
                engine=self.name,
                version=self.version,
                method="echo",
                params={},
                reference_date=self.reference_date,
                window_start=min(dates),
                window_end=max(dates),
                n_input_rows=len(df),
                warnings=self.get_validation_warnings(df),
            ),
            local_dates=dates,
        )


@pytest.mark.parametrize(
    ("bad_records", "expected_row", "expected_field"),
    [
        (
            [{"id": "1", "amount": "abc", "transaction_date": "2026-11-05T08:00:00+07:00"}],
            0,
            "amount",
        ),
        (
            [{"id": "1", "amount": -5, "transaction_date": "2026-11-05T08:00:00+07:00"}],
            0,
            "amount",
        ),
        (
            [{"id": "1", "amount": 0, "transaction_date": "2026-11-05T08:00:00+07:00"}],
            0,
            "amount",
        ),
        (
            [{"id": "1", "amount": float("nan"), "transaction_date": "2026-11-05T08:00:00+07:00"}],
            0,
            "amount",
        ),
        (
            [{"id": "1", "amount": float("inf"), "transaction_date": "2026-11-05T08:00:00+07:00"}],
            0,
            "amount",
        ),
        (
            [{"id": "1", "amount": True, "transaction_date": "2026-11-05T08:00:00+07:00"}],
            0,
            "amount",
        ),
        (
            [{"id": "1", "amount": Decimal("40000")}],
            0,
            "transaction_date",
        ),
        (
            [{"id": "1", "amount": Decimal("40000"), "transaction_date": "2026-13-40"}],
            0,
            "transaction_date",
        ),
        (
            [{"id": "1", "amount": Decimal("40000"), "transaction_date": 12345}],
            0,
            "transaction_date",
        ),
        (
            [{"id": "  ", "amount": Decimal("40000"), "transaction_date": "2026-11-05"}],
            0,
            "id",
        ),
        (
            [
                {"id": "dup-1", "amount": Decimal("40000"), "transaction_date": "2026-11-05"},
                {"id": "dup-1", "amount": Decimal("50000"), "transaction_date": "2026-11-06"},
            ],
            1,
            "id",
        ),
    ],
)
def test_invalid_rows_raise(
    bad_records: list[dict[str, Any]],
    expected_row: int,
    expected_field: str,
) -> None:
    """Dữ liệu sai kiểu/âm/NaN/thiếu ngày/ngày sai/`id` trùng phải ném InvalidEngineInputError có chỉ số dòng."""
    with pytest.raises(InvalidEngineInputError) as exc_info:
        validate_transactions(bad_records, tz=VN_TZ)

    matching = [
        err
        for err in exc_info.value.errors
        if err["row"] == expected_row and err["field"] == expected_field
    ]
    assert matching, f"Không tìm thấy lỗi ở row={expected_row}, field={expected_field}: {exc_info.value.errors}"


def test_collects_all_errors_across_rows() -> None:
    """Không dừng ở lỗi đầu tiên: ví dụ Q2.9 phải liệt kê đủ 3 lỗi trên 2 dòng."""
    records = [
        {"id": "1", "amount": "abc", "transaction_date": "2026-11-01"},
        {"id": "1", "amount": -5, "transaction_date": "2026-11-02"},
    ]

    with pytest.raises(InvalidEngineInputError) as exc_info:
        validate_transactions(records, tz=VN_TZ)

    error_pairs = {(err["row"], err["field"]) for err in exc_info.value.errors}
    assert (0, "amount") in error_pairs
    assert (1, "amount") in error_pairs
    assert (1, "id") in error_pairs


def test_naive_datetime_assumed_local_with_warning() -> None:
    """Datetime naive được coi là giờ Việt Nam kèm warning; datetime UTC được quy đổi đúng sang ngày VN."""
    analyzer = _TimezoneEchoAnalyzer(reference_date=date(2026, 11, 5))

    # Trường hợp 1: naive datetime -> gán Asia/Ho_Chi_Minh và có warning trong meta.warnings
    naive_records = [
        {
            "id": "tx-naive",
            "amount": Decimal("39000"),
            "transaction_date": "2026-11-05 06:30:00",
            "category_id": None,
            "category__is_essential": None,
        }
    ]
    naive_res = analyzer.analyze(naive_records)
    assert naive_res.status == AnalysisStatus.OK
    assert naive_res.local_dates == (date(2026, 11, 5),)
    assert "naive_datetime_assumed_local" in naive_res.meta.warnings
    assert "missing_is_essential_assumed_true" in naive_res.meta.warnings

    # Kiểm tra chuẩn hóa cột tùy chọn trực tiếp trên DataFrame trả về từ validate_transactions.
    clean_df = validate_transactions(naive_records, tz=VN_TZ)
    assert str(clean_df["transaction_date"].dt.tz) == "Asia/Ho_Chi_Minh"
    assert clean_df["category_id"].iloc[0] == "UNCATEGORIZED"
    assert bool(clean_df["category__is_essential"].iloc[0]) is True

    # Trường hợp 2: 2026-11-04T23:30:00Z = 06:30 ngày 2026-11-05 giờ VN (không có warning naive).
    utc_records = [
        {
            "id": "tx-utc",
            "amount": Decimal("45000"),
            "transaction_date": "2026-11-04T23:30:00Z",
        }
    ]
    utc_res = analyzer.analyze(utc_records)
    assert utc_res.local_dates == (date(2026, 11, 5),)
    assert "naive_datetime_assumed_local" not in utc_res.meta.warnings
