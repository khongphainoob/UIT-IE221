"""Unit test thuần Python cho `BurnRateForecaster` và `preprocessing.py` (không dùng DB)."""
from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from apps.finance.engines.burn_rate_engine import BurnRateForecaster
from apps.finance.engines.contracts import AnalysisStatus, VN_TZ
from apps.finance.engines.exceptions import InvalidEngineInputError

SEED_CSV_PATH = Path(__file__).resolve().parents[2] / "data" / "uit_student_expenses_dataset.csv"


def _make_daily_records(
    *,
    start: date,
    amounts: list[int | Decimal],
    hour: int = 12,
    category_id: str = "cat-food",
    prefix: str = "tx",
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for offset, amt in enumerate(amounts):
        if Decimal(amt) <= 0:
            continue
        tx_day = start + timedelta(days=offset)
        tx_dt = datetime(tx_day.year, tx_day.month, tx_day.day, hour, 0, tzinfo=VN_TZ)
        records.append(
            {
                "id": f"{prefix}-{offset}",
                "amount": Decimal(str(amt)),
                "transaction_date": tx_dt,
                "category_id": category_id,
                "category__name": "Ăn uống",
                "category__is_essential": True,
            }
        )
    return records


def test_constant_spend_exact_forecast() -> None:
    """30 ngày x 50.000đ, số dư 1.000.000đ, ref=2026-11-10 -> cạn đúng 2026-11-30, limit=47.619."""
    ref = date(2026, 11, 10)
    start = ref - timedelta(days=29)
    records = _make_daily_records(start=start, amounts=[50000] * 30)

    forecaster = BurnRateForecaster(
        reference_date=ref,
        tz=VN_TZ,
        current_balance=Decimal("1000000"),
        safety_buffer=Decimal("0"),
    )
    res = forecaster.analyze(records)

    assert res.status == AnalysisStatus.OK
    assert res.meta.method == "huber_daily_trend"
    assert res.days_observed == 30
    assert res.active_spending_days == 30
    assert res.daily_burn_rate == Decimal("50000")
    assert res.days_until_exhaustion == 20
    assert res.predicted_exhaustion_date == date(2026, 11, 30)
    assert res.remaining_days_in_month == 21
    assert res.recommended_daily_limit == Decimal("47619")
    assert res.is_burn_rate_critical is False


def test_zero_days_are_filled() -> None:
    """Chi 50.000đ cách ngày trong 30 ngày -> phải điền 15 ngày 0đ (mean = 25.000, huber ≈ 22.583)."""
    ref = date(2026, 11, 10)
    start = ref - timedelta(days=29)
    amounts = [50000 if i % 2 == 0 else 0 for i in range(30)]
    records = _make_daily_records(start=start, amounts=amounts)

    res = BurnRateForecaster(
        reference_date=ref,
        current_balance=Decimal("1000000"),
    ).analyze(records)

    assert res.days_observed == 30
    assert res.active_spending_days == 15
    assert res.method_comparison["mean_baseline"] == Decimal("25000")
    assert res.method_comparison["huber_daily_trend"] == Decimal("22583")
    assert res.daily_burn_rate < Decimal("30000")


def test_trailing_idle_days_reduce_burn() -> None:
    """CS02: Chi 15 ngày đầu (60k/ngày), 15 ngày cuối về quê không chi -> kéo đủ 30 ngày -> mean = 30k."""
    ref = date(2026, 11, 30)
    start = ref - timedelta(days=29)
    records = _make_daily_records(start=start, amounts=[60000] * 15)

    res = BurnRateForecaster(
        reference_date=ref,
        current_balance=Decimal("900000"),
    ).analyze(records)

    assert res.days_observed == 30
    assert res.active_spending_days == 15
    assert res.method_comparison["mean_baseline"] == Decimal("30000")
    assert res.daily_burn_rate < Decimal("60000")


def test_fixed_ktx_bill_excluded() -> None:
    """CS03: Tiền phòng KTX 450.000đ tách riêng khỏi chi biến đổi -> burn rate vẫn = 50.000."""
    ref = date(2026, 11, 10)
    start = ref - timedelta(days=29)
    records = _make_daily_records(start=start, amounts=[50000] * 30, category_id="cat-food")
    records.append(
        {
            "id": "ktx-bill-1",
            "amount": Decimal("450000"),
            "transaction_date": datetime(2026, 11, 3, 14, 0, tzinfo=VN_TZ),
            "category_id": "cat-ktx",
            "category__name": "Tiền phòng KTX",
            "category__is_essential": True,
        }
    )

    res = BurnRateForecaster(
        reference_date=ref,
        current_balance=Decimal("1000000"),
        fixed_category_ids=frozenset({"cat-ktx"}),
    ).analyze(records)

    assert res.daily_burn_rate == Decimal("50000")
    assert res.fixed_costs_in_window == Decimal("450000")
    assert res.predicted_exhaustion_date == date(2026, 11, 30)


def test_pending_bill_reduces_available_balance() -> None:
    """Hóa đơn 450.000đ PENDING bị trừ khỏi available_balance và kéo ngày cạn ví sớm hơn."""
    ref = date(2026, 11, 10)
    start = ref - timedelta(days=29)
    records = _make_daily_records(start=start, amounts=[50000] * 30)

    res = BurnRateForecaster(
        reference_date=ref,
        current_balance=Decimal("1000000"),
        pending_fixed_bills=Decimal("450000"),
    ).analyze(records)

    assert res.available_balance == Decimal("550000")
    assert res.days_until_exhaustion == 11
    assert res.predicted_exhaustion_date == date(2026, 11, 21)
    assert res.is_burn_rate_critical is True


def test_single_spike_huber_robust() -> None:
    """F6: 30 x 50.000đ + ngày thứ 16 (index 15) thêm 1.500.000đ -> Huber ≈ 50.000, Linear ≈ 104.839, Mean = 100.000."""
    ref = date(2026, 11, 10)
    start = ref - timedelta(days=29)
    amounts = [50000] * 30
    amounts[15] += 1500000
    records = _make_daily_records(start=start, amounts=amounts)

    res = BurnRateForecaster(
        reference_date=ref,
        current_balance=Decimal("1000000"),
    ).analyze(records)

    huber = res.method_comparison["huber_daily_trend"]
    assert abs(int(huber) - 50000) <= 500
    assert huber == Decimal("50000")
    assert res.method_comparison["mean_baseline"] == Decimal("100000")
    assert res.method_comparison["linear_daily_trend"] == Decimal("104839")


@pytest.mark.parametrize(
    (
        "scenario",
        "records_fn",
        "balance",
        "pending",
        "expected_status",
        "expect_date_is_ref",
        "expect_date_none",
        "expected_warning",
    ),
    [
        (
            "single_transaction",
            lambda ref: _make_daily_records(start=ref, amounts=[40000]),
            Decimal("2000000"),
            Decimal("0"),
            AnalysisStatus.INSUFFICIENT_DATA,
            False,
            True,
            None,
        ),
        (
            "zero_balance",
            lambda ref: _make_daily_records(start=ref - timedelta(days=29), amounts=[50000] * 30),
            Decimal("0"),
            Decimal("0"),
            AnalysisStatus.NON_POSITIVE_BALANCE,
            True,
            False,
            None,
        ),
        (
            "negative_available_balance",
            lambda ref: _make_daily_records(start=ref - timedelta(days=29), amounts=[50000] * 30),
            Decimal("300000"),
            Decimal("450000"),
            AnalysisStatus.NON_POSITIVE_BALANCE,
            True,
            False,
            None,
        ),
        (
            "zero_variable_spend",
            lambda ref: [
                {
                    "id": "fixed-only-1",
                    "amount": Decimal("450000"),
                    "transaction_date": datetime(2026, 11, 1, 10, 0, tzinfo=VN_TZ),
                    "category_id": "cat-ktx",
                },
                {
                    "id": "fixed-only-2",
                    "amount": Decimal("90000"),
                    "transaction_date": datetime(2026, 11, 10, 10, 0, tzinfo=VN_TZ),
                    "category_id": "cat-ktx",
                },
            ],
            Decimal("1000000"),
            Decimal("0"),
            AnalysisStatus.ZERO_BURN,
            False,
            True,
            None,
        ),
        (
            "beyond_horizon",
            lambda ref: _make_daily_records(start=ref - timedelta(days=29), amounts=[50000] * 30),
            Decimal("30000000"),
            Decimal("0"),
            AnalysisStatus.OK,
            False,
            True,
            "beyond_horizon",
        ),
        (
            "huber_negative_fallback",
            # Chi rất lớn ở đầu cửa sổ, sau đó về mức nhỏ giảm dần khiến đường xu hướng Huber cắt dưới 0 ở t=29.
            lambda ref: _make_daily_records(
                start=ref - timedelta(days=29),
                amounts=[200000 - i * 12000 if i < 16 else 5000 for i in range(30)],
            ),
            Decimal("1000000"),
            Decimal("0"),
            AnalysisStatus.OK,
            False,
            False,
            "huber_fallback_to_mean",
        ),
    ],
)
def test_edge_statuses(
    scenario: str,
    records_fn,
    balance: Decimal,
    pending: Decimal,
    expected_status: AnalysisStatus,
    expect_date_is_ref: bool,
    expect_date_none: bool,
    expected_warning: str | None,
) -> None:
    """Mọi trường hợp biên trong bảng §5.5 phải trả đúng status, ngày cạn và hạn mức."""
    ref = date(2026, 11, 10)
    forecaster = BurnRateForecaster(
        reference_date=ref,
        current_balance=balance,
        pending_fixed_bills=pending,
        fixed_category_ids=frozenset({"cat-ktx"}),
    )
    res = forecaster.analyze(records_fn(ref))

    assert res.status == expected_status, f"Sai status ở kịch bản {scenario}"
    if expect_date_is_ref:
        assert res.predicted_exhaustion_date == ref
        assert res.recommended_daily_limit == Decimal("0")
    elif expect_date_none:
        assert res.predicted_exhaustion_date is None
        assert res.recommended_daily_limit > Decimal("0")
    else:
        assert res.predicted_exhaustion_date is not None

    if expected_warning:
        assert expected_warning in res.meta.warnings
        if expected_warning == "huber_fallback_to_mean":
            assert res.meta.method == "mean_baseline"


def test_vn_timezone_day_boundary() -> None:
    """CS05: Giao dịch 23:30 UTC ngày 04/11 là 06:30 sáng ngày 05/11 giờ VN (không dồn sang 04/11)."""
    ref = date(2026, 11, 10)
    start = date(2026, 10, 20)
    records = _make_daily_records(start=start, amounts=[50000] * 10, prefix="base")
    records.extend(
        [
            {
                "id": "utc-late-1",
                "amount": Decimal("40000"),
                "transaction_date": "2026-11-04T23:30:00Z",
            },
            {
                "id": "utc-day-2",
                "amount": Decimal("10000"),
                "transaction_date": "2026-11-05T05:00:00Z",
            },
        ]
    )

    res = BurnRateForecaster(
        reference_date=ref,
        tz=VN_TZ,
        current_balance=Decimal("1000000"),
    ).analyze(records)

    trend_by_date = {item["date"]: item["daily_variable"] for item in res.daily_trend}
    assert trend_by_date["2026-11-04"] == 0
    assert trend_by_date["2026-11-05"] == 50000


def test_deterministic() -> None:
    """Đảo thứ tự input hoặc chạy lại nhiều lần phải cho kết quả và JSON giống hệt nhau."""
    ref = date(2026, 11, 10)
    records = _make_daily_records(
        start=ref - timedelta(days=29),
        amounts=[40000 + (i % 5) * 5000 for i in range(30)],
    )
    reversed_records = list(reversed(records))

    forecaster = BurnRateForecaster(reference_date=ref, current_balance=Decimal("1500000"))
    res_1 = forecaster.analyze(records)
    res_2 = forecaster.analyze(reversed_records)

    assert res_1 == res_2
    assert res_1.to_dict() == res_2.to_dict()


def test_seed_student_24520001_reasonable() -> None:
    """Chạy trên dữ liệu thật của SV 24520001 trong CSV seed -> status OK, ngày cạn >= ref, limit > 0."""
    ref = date(2026, 11, 23)
    now_dt = datetime(ref.year, ref.month, ref.day, 12, 0, tzinfo=VN_TZ)
    records: list[dict[str, Any]] = []

    with SEED_CSV_PATH.open("r", encoding="utf-8", newline="") as handle:
        for idx, row in enumerate(csv.DictReader(handle)):
            if row["student_code"] != "24520001" or row["transaction_type"] != "EXPENSE":
                continue
            day_off = int(row["day_offset"])
            hour, minute = int(row["hour"]), int(row["minute"])
            if row["force_current_month"] == "1":
                safe_back = min(max(day_off, 0), max(now_dt.day - 1, 0))
                tx_dt = (now_dt - timedelta(days=safe_back)).replace(
                    hour=hour, minute=minute, second=0, microsecond=0
                )
            else:
                tx_dt = (now_dt - timedelta(days=day_off)).replace(
                    hour=hour, minute=minute, second=0, microsecond=0
                )
            cat_name = row["category_name"]
            records.append(
                {
                    "id": f"seed-{idx}",
                    "amount": Decimal(row["amount_vnd"]),
                    "transaction_date": tx_dt,
                    "category_id": cat_name,
                    "category__name": cat_name,
                    "category__is_essential": row["is_essential"] == "1",
                }
            )

    res = BurnRateForecaster(
        reference_date=ref,
        tz=VN_TZ,
        current_balance=Decimal("2500000"),
        pending_fixed_bills=Decimal("450000"),
        fixed_category_ids=frozenset(
            {"Tiền phòng KTX & Điện nước", "Viễn thông & Internet 4G"}
        ),
    ).analyze(records)

    assert res.status == AnalysisStatus.OK
    assert res.predicted_exhaustion_date is not None
    assert res.predicted_exhaustion_date >= ref
    assert res.recommended_daily_limit > Decimal("0")
    assert res.fixed_costs_in_window >= Decimal("450000")


def test_constructor_rejects_float_balance_with_invalid_input_error() -> None:
    """Tuân thủ Luật cứng #4: không nhận float cho số dư ví."""
    with pytest.raises(InvalidEngineInputError):
        BurnRateForecaster(
            reference_date=date(2026, 11, 10),
            current_balance=1000000.0,  # type: ignore[arg-type]
        )
