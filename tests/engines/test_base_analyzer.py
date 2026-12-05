"""Unit test thuần Python cho `BaseFinancialAnalyzer` và bộ contract trong `contracts.py`."""
from __future__ import annotations

import json
from dataclasses import FrozenInstanceError, dataclass
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from apps.finance.engines.base_analyzer import BaseFinancialAnalyzer
from apps.finance.engines.contracts import AnalysisResult, AnalysisStatus, EngineMeta, VN_TZ
from apps.finance.engines.exceptions import InvalidEngineInputError


@dataclass(frozen=True, slots=True)
class _DummyResult(AnalysisResult):
    total_amount: Decimal
    forecast_date: date | None = None


class _SpyAnalyzer(BaseFinancialAnalyzer[_DummyResult]):
    """Engine giả lập ghi lại thứ tự các hook được Template Method `analyze()` gọi."""

    name = "spy_analyzer"
    version = "1.0.0"

    def __init__(self, *, reference_date: date, min_rows: int = 2) -> None:
        super().__init__(reference_date=reference_date, tz=VN_TZ)
        self._min_rows = min_rows
        self.call_order: list[str] = []

    def preprocess(self, df: pd.DataFrame) -> pd.DataFrame:
        self.call_order.append("preprocess")
        return df.copy()

    def has_enough_data(self, df: pd.DataFrame) -> bool:
        self.call_order.append("has_enough_data")
        return len(df) >= self._min_rows

    def insufficient_result(self, df: pd.DataFrame) -> _DummyResult:
        self.call_order.append("insufficient_result")
        meta = EngineMeta(
            engine=self.name,
            version=self.version,
            method="spy",
            params={"min_rows": self._min_rows},
            reference_date=self.reference_date,
            window_start=None,
            window_end=None,
            n_input_rows=len(df),
            warnings=self.get_validation_warnings(df),
        )
        return _DummyResult(
            status=AnalysisStatus.INSUFFICIENT_DATA,
            meta=meta,
            total_amount=Decimal("0"),
            forecast_date=None,
        )

    def compute(self, df: pd.DataFrame) -> _DummyResult:
        self.call_order.append("compute")
        total = Decimal(str(round(float(df["amount"].sum()), 2)))
        meta = EngineMeta(
            engine=self.name,
            version=self.version,
            method="spy",
            params={"min_rows": self._min_rows},
            reference_date=self.reference_date,
            window_start=df["transaction_date"].min().date(),
            window_end=df["transaction_date"].max().date(),
            n_input_rows=len(df),
            warnings=self.get_validation_warnings(df),
        )
        return _DummyResult(
            status=AnalysisStatus.OK,
            meta=meta,
            total_amount=total,
            forecast_date=self.reference_date,
        )


def test_cannot_instantiate_abstract_base() -> None:
    """Không thể khởi tạo trực tiếp lớp trừu tượng BaseFinancialAnalyzer."""
    with pytest.raises(TypeError):
        BaseFinancialAnalyzer(reference_date=date(2026, 11, 10))  # type: ignore[abstract]


def test_subclass_missing_compute_raises_type_error() -> None:
    """Lớp con thiếu bất kỳ @abstractmethod nào (ví dụ `compute`) sẽ lỗi lúc khởi tạo."""

    class IncompleteAnalyzer(BaseFinancialAnalyzer[_DummyResult]):
        name = "incomplete"
        version = "1.0.0"

        def preprocess(self, df: pd.DataFrame) -> pd.DataFrame:
            return df

        def has_enough_data(self, df: pd.DataFrame) -> bool:
            return True

        def insufficient_result(self, df: pd.DataFrame) -> _DummyResult:
            raise AssertionError("Not reached")

    with pytest.raises(TypeError, match="compute"):
        IncompleteAnalyzer(reference_date=date(2026, 11, 10))  # type: ignore[abstract]


def test_analyze_calls_hooks_in_order() -> None:
    """Template Method `analyze()` luôn chạy đúng thứ tự hook và hỗ trợ tái sử dụng stateless."""
    analyzer = _SpyAnalyzer(reference_date=date(2026, 11, 10), min_rows=2)
    records = [
        {"id": "1", "amount": Decimal("40000"), "transaction_date": "2026-11-08T09:00:00+07:00"},
        {"id": "2", "amount": Decimal("50000"), "transaction_date": "2026-11-09T12:00:00+07:00"},
    ]

    result = analyzer.analyze(records)

    assert analyzer.call_order == ["preprocess", "has_enough_data", "compute"]
    assert result.status == AnalysisStatus.OK
    assert analyzer.export_report(result) == result.to_dict()

    # Tái sử dụng cùng một thực thể analyzer với tập dữ liệu thiếu mẫu (stateless).
    analyzer.call_order.clear()
    short_result = analyzer.analyze(records[:1])
    assert analyzer.call_order == ["preprocess", "has_enough_data", "insufficient_result"]
    assert short_result.status == AnalysisStatus.INSUFFICIENT_DATA


def test_empty_input_returns_insufficient_not_exception() -> None:
    """Danh sách rỗng hoặc DataFrame rỗng là hợp lệ và trả về INSUFFICIENT_DATA."""
    analyzer = _SpyAnalyzer(reference_date=date(2026, 11, 10), min_rows=1)

    res_list = analyzer.analyze([])
    res_df = analyzer.analyze(pd.DataFrame())

    assert res_list.status == AnalysisStatus.INSUFFICIENT_DATA
    assert res_list.meta.n_input_rows == 0
    assert res_df.status == AnalysisStatus.INSUFFICIENT_DATA
    assert res_df.meta.n_input_rows == 0


def test_result_is_frozen_and_json_safe() -> None:
    """Kết quả bất biến (kể cả `meta.params`) và `to_dict()` serialize được bằng `json.dumps`."""
    meta = EngineMeta(
        engine="burn_rate_forecaster",
        version="2.0.0",
        method="huber_daily_trend",
        params={"lookback_days": 30, "z_threshold": 3.5},
        reference_date=date(2026, 11, 10),
        window_start=date(2026, 10, 12),
        window_end=date(2026, 11, 10),
        n_input_rows=30,
        warnings=("naive_datetime_assumed_local",),
    )
    result = _DummyResult(
        status=AnalysisStatus.OK,
        meta=meta,
        total_amount=Decimal("47619.60"),
        forecast_date=date(2026, 11, 30),
    )

    assert result.status == "OK"

    with pytest.raises(FrozenInstanceError):
        result.status = AnalysisStatus.ZERO_BURN  # type: ignore[misc]

    with pytest.raises(FrozenInstanceError):
        result.total_amount = Decimal("0")  # type: ignore[misc]

    with pytest.raises(TypeError):
        result.meta.params["lookback_days"] = 7  # type: ignore[index]

    # slots=True: đối tượng không có __dict__ nên không thể gắn thuộc tính mới tự do.
    assert not hasattr(result, "__dict__")
    assert not hasattr(result.meta, "__dict__")
    with pytest.raises((FrozenInstanceError, AttributeError, TypeError)):
        result.meta.extra_field = 123  # type: ignore[attr-defined]

    payload = result.to_dict()
    encoded = json.dumps(payload, ensure_ascii=False)
    decoded = json.loads(encoded)

    assert decoded["status"] == "OK"
    assert decoded["total_amount"] == 47620
    assert decoded["forecast_date"] == "2026-11-30"
    assert decoded["meta"]["reference_date"] == "2026-11-10"
    assert decoded["meta"]["params"] == {"lookback_days": 30, "z_threshold": 3.5}
    assert decoded["meta"]["warnings"] == ["naive_datetime_assumed_local"]


def test_reference_date_must_be_strictly_date() -> None:
    """Constructor phải nhận `reference_date` keyword-only đúng kiểu `datetime.date`."""
    with pytest.raises(TypeError):
        _SpyAnalyzer(date(2026, 11, 10))  # type: ignore[misc]

    with pytest.raises(InvalidEngineInputError):
        _SpyAnalyzer(reference_date=pd.Timestamp("2026-11-10").to_pydatetime())
