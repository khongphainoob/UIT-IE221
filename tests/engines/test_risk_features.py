"""Unit test thuần Python cho `compute_risk_features` (đặc trưng dùng chung train Berka & serving).

Ví dụ tính tay (cửa sổ 14 ngày 01..14/11/2026, ref = 14/11):
    - Thu 3.000.000đ ngày 01/11; chi 100.000đ mỗi ngày 01..14; tiền phòng KTX (cố định) 500.000đ ngày 05/11.
    - Sau ref: chi 200.000đ ngày 20/11; số dư hiện tại 2.000.000đ -> số dư tại ref = 2.200.000đ.
    - Thu nhập tháng I = 3.000.000 / (14/30) = 6.428.571đ.
    - Số dư cuối ngày: 01/11 = 4,0tr, 02 = 3,9tr, 03 = 3,8tr, 04 = 3,7tr, 05 = 3,1tr, 06..14 giảm 0,1tr/ngày tới 2,2tr.
"""
from __future__ import annotations

from datetime import date

import pytest

from apps.finance.engines.contracts import VN_TZ
from apps.finance.engines.exceptions import InvalidEngineInputError
from apps.finance.engines.risk_features import RISK_FEATURE_NAMES, compute_risk_features
from apps.finance.engines.validation import validate_transactions

REQUIRED = {"id", "amount", "transaction_date", "transaction_type"}
REF = date(2026, 11, 14)
MONTHLY_INCOME = 3_000_000 / (14 / 30)


def _records() -> list[dict]:
    rows = [
        {"id": "inc", "amount": 3_000_000, "transaction_date": "2026-11-01T08:00:00+07:00",
         "transaction_type": "INCOME", "category_id": "allowance"},
        {"id": "rent", "amount": 500_000, "transaction_date": "2026-11-05T09:00:00+07:00",
         "transaction_type": "EXPENSE", "category_id": "ktx"},
        # Chuyển khoản nội bộ giữa 2 ví: không làm đổi tổng số dư nên phải bị bỏ qua.
        {"id": "tf", "amount": 999_999, "transaction_date": "2026-11-06T10:00:00+07:00",
         "transaction_type": "TRANSFER", "category_id": None},
        # 23:30 UTC ngày 14/11 = 06:30 sáng 15/11 giờ VN -> thuộc ngày SAU ref.
        {"id": "after", "amount": 200_000, "transaction_date": "2026-11-14T23:30:00Z",
         "transaction_type": "EXPENSE", "category_id": "food"},
    ]
    rows += [
        {"id": f"food{d}", "amount": 100_000, "transaction_date": f"2026-11-{d:02d}T12:00:00+07:00",
         "transaction_type": "EXPENSE", "category_id": "food"}
        for d in range(1, 15)
    ]
    return rows


def _features():
    df = validate_transactions(_records(), REQUIRED, tz=VN_TZ)
    return compute_risk_features(
        df,
        current_balance=2_000_000,
        reference_date=REF,
        tz=VN_TZ,
        window_days=14,
        fixed_category_ids=frozenset({"ktx"}),
    )


def test_hand_calculated_example_matches_all_nine_features() -> None:
    fv = _features()
    assert tuple(fv.values.keys()) == RISK_FEATURE_NAMES
    assert fv.balance_at_reference == pytest.approx(2_200_000)
    assert fv.income_total == pytest.approx(3_000_000)
    assert fv.expense_total == pytest.approx(1_900_000)
    assert fv.history_days == 14

    v = fv.values
    assert v["expense_to_income"] == pytest.approx(1_900_000 / 3_000_000)
    assert v["min_balance_months"] == pytest.approx(2_200_000 / MONTHLY_INCOME)
    assert v["end_balance_months"] == pytest.approx(2_200_000 / MONTHLY_INCOME)
    assert v["mean_balance_months"] == pytest.approx((41_900_000 / 14) / MONTHLY_INCOME)
    # Ngưỡng "số dư thấp" = 0,5 · I ≈ 3,21tr -> các ngày 05..14/11 (10/14 ngày).
    assert v["low_balance_day_share"] == pytest.approx(10 / 14)
    # Tuần 1 (01..07) chi 1,2tr, tuần 2 (08..14) chi 0,7tr -> std(ddof=1)/mean.
    assert v["weekly_expense_cv"] == pytest.approx((500_000 / 2**0.5) / 950_000)
    assert v["fixed_expense_share"] == pytest.approx(500_000 / 1_900_000)
    assert v["balance_trend_months"] == pytest.approx((2_200_000 - 4_000_000) / MONTHLY_INCOME)
    assert v["expense_growth"] == pytest.approx(700_000 / 1_200_000)


def test_empty_history_returns_zero_history_and_no_income() -> None:
    df = validate_transactions([], REQUIRED, tz=VN_TZ)
    fv = compute_risk_features(df, current_balance=500_000, reference_date=REF, window_days=14)
    assert fv.history_days == 0
    assert fv.income_total == 0
    assert fv.values["expense_to_income"] == 0
    assert fv.values["fixed_expense_share"] == 0
    assert fv.values["weekly_expense_cv"] == 0


def test_values_are_currency_independent() -> None:
    """Nhân mọi số tiền với cùng 1 hệ số (VNĐ -> CZK) thì đặc trưng tỷ lệ không đổi."""
    scaled = [dict(r, amount=r["amount"] / 1000) for r in _records()]
    df = validate_transactions(scaled, REQUIRED, tz=VN_TZ)
    fv_scaled = compute_risk_features(
        df, current_balance=2_000, reference_date=REF, window_days=14, fixed_category_ids={"ktx"}
    )
    for name, value in _features().values.items():
        assert fv_scaled.values[name] == pytest.approx(value), name


@pytest.mark.parametrize("bad_window", [7, 0, True, 30.5])
def test_invalid_window_is_rejected(bad_window) -> None:
    df = validate_transactions([], REQUIRED, tz=VN_TZ)
    with pytest.raises(InvalidEngineInputError):
        compute_risk_features(df, current_balance=0, reference_date=REF, window_days=bad_window)
