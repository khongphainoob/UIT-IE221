"""Unit test thuần Python cho `FinancialHealthScorer` (không dùng DB)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from apps.finance.engines.contracts import AnalysisStatus, RiskLevel, VN_TZ
from apps.finance.engines.health_score import FinancialHealthScorer


def _make_month_expenses(
    *,
    month_day: date,
    essential_total: int,
    non_essential_total: int,
    n_tx: int = 20,
    n_anomalies: int = 1,
) -> list[dict[str, Any]]:
    """Tạo đúng `n_tx` giao dịch trong tháng hiện tại sao cho tổng thiết yếu/không thiết yếu & tỷ lệ anomaly chính xác."""
    records: list[dict[str, Any]] = []
    # Chia thành n_ess giao dịch thiết yếu và n_non giao dịch không thiết yếu (mặc định 12 + 8 = 20).
    n_ess = n_tx // 2
    n_non = n_tx - n_ess
    ess_each = Decimal(essential_total) / Decimal(n_ess)
    non_each = Decimal(non_essential_total) / Decimal(n_non)

    for idx in range(n_tx):
        is_ess = idx < n_ess
        amt = ess_each if is_ess else non_each
        day = min(max(1, (idx % month_day.day) + 1), month_day.day)
        records.append(
            {
                "id": f"m-{idx}",
                "amount": amt,
                "transaction_date": datetime(
                    month_day.year, month_day.month, day, 12, 0, tzinfo=VN_TZ
                ),
                "category__is_essential": is_ess,
                "is_anomaly": idx < n_anomalies,
            }
        )
    return records


def test_health_score_components_and_weights() -> None:
    """Q6.1: Khớp 100% ví dụ tính tay 80 / 62.5 / 75 / 50 / 100 -> 72.75 -> 73 (WARNING); tổng trọng số = 1."""
    ref = date(2026, 11, 15)  # ngày 15 của tháng 11 (30 ngày) -> còn 16 ngày
    # Tổng chi = 2.700.000đ, tỷ lệ không thiết yếu = 40% (1.080.000đ), thiết yếu = 60% (1.620.000đ).
    # Tổng 20 giao dịch, 1 anomaly -> anomaly_rate = 5%.
    records = _make_month_expenses(
        month_day=ref,
        essential_total=1_620_000,
        non_essential_total=1_080_000,
        n_tx=20,
        n_anomalies=1,
    )

    scorer = FinancialHealthScorer(
        reference_date=ref,
        tz=VN_TZ,
        monthly_budget_limit=Decimal("4500000"),
        income_mtd=Decimal("4500000"),
        days_until_exhaustion=10,
        remaining_days_in_month=16,
        burn_status=AnalysisStatus.OK,
        recommended_daily_limit=Decimal("112500"),
    )
    res = scorer.analyze(records)

    assert res.status == AnalysisStatus.OK
    by_name = {comp.name: comp for comp in res.components}
    assert by_name["budget_pace"].score == pytest.approx(80.0, abs=0.05)
    assert by_name["runway"].score == pytest.approx(62.5, abs=0.05)
    assert by_name["essential_mix"].score == pytest.approx(75.0, abs=0.05)
    assert by_name["anomaly_rate"].score == pytest.approx(50.0, abs=0.05)
    assert by_name["cashflow"].score == pytest.approx(100.0, abs=0.05)

    assert sum(c.weight for c in res.components) == pytest.approx(1.0, abs=1e-4)
    assert res.financial_health_score == 73
    assert res.risk_level == RiskLevel.WARNING
    assert res.saving_recommendation["strategy_mode"] == "EMERGENCY_SURVIVAL"

    # Q6.3: Khi chưa đặt ngân sách tháng, loại `budget_pace`, chuẩn hóa lại trọng số và thêm warning.
    no_budget_res = FinancialHealthScorer(
        reference_date=ref,
        tz=VN_TZ,
        monthly_budget_limit=None,
        income_mtd=Decimal("4500000"),
        days_until_exhaustion=10,
        remaining_days_in_month=16,
        burn_status=AnalysisStatus.OK,
    ).analyze(records)
    assert "missing_monthly_budget" in no_budget_res.meta.warnings
    assert "budget_pace" not in {c.name for c in no_budget_res.components}
    assert sum(c.weight for c in no_budget_res.components) == pytest.approx(1.0, abs=1e-3)


def test_health_score_uses_current_month_only() -> None:
    """CS11 / G3: Giao dịch khổng lồ của tháng trước không được cộng vào `budget_pace` tháng hiện tại."""
    ref = date(2026, 11, 15)
    last_month_heavy = [
        {
            "id": f"prev-{i}",
            "amount": Decimal("1500000"),
            "transaction_date": datetime(2026, 10, i + 1, 12, 0, tzinfo=VN_TZ),
            "category__is_essential": False,
            "is_anomaly": True,
        }
        for i in range(10)
    ]
    current_month_light = _make_month_expenses(
        month_day=ref,
        essential_total=1_800_000,
        non_essential_total=200_000,
        n_tx=10,
        n_anomalies=0,
    )

    res = FinancialHealthScorer(
        reference_date=ref,
        monthly_budget_limit=Decimal("4500000"),
        income_mtd=Decimal("4500000"),
        days_until_exhaustion=20,
        remaining_days_in_month=16,
        burn_status=AnalysisStatus.OK,
    ).analyze(last_month_heavy + current_month_light)

    by_name = {comp.name: comp for comp in res.components}
    # Ngân sách phân bổ tới ngày 15/30 = 2.250.000đ; chi tháng 11 chỉ 2.000.000đ -> pace < 1 -> 100 điểm.
    assert by_name["budget_pace"].score == 100.0
    assert res.spending_structure["total_spent"] == 2_000_000


@pytest.mark.parametrize(
    ("non_ess_total", "spent_ess_total", "days_left", "burn_status", "expected_band", "expected_mode"),
    [
        # Tốt mọi mặt (>= 75 -> SAFE)
        (200_000, 1_800_000, 25, AnalysisStatus.OK, RiskLevel.SAFE, "BALANCED_ALLOCATION"),
        # Trung bình (50..74 -> WARNING)
        (1_080_000, 1_620_000, 10, AnalysisStatus.OK, RiskLevel.WARNING, "EMERGENCY_SURVIVAL"),
        # Nguy kịch (< 50 -> HIGH_RISK_BROKE)
        (3_500_000, 1_500_000, 0, AnalysisStatus.NON_POSITIVE_BALANCE, RiskLevel.HIGH_RISK_BROKE, "EMERGENCY_SURVIVAL"),
    ],
)
def test_health_bands(
    non_ess_total: int,
    spent_ess_total: int,
    days_left: int,
    burn_status: AnalysisStatus,
    expected_band: RiskLevel,
    expected_mode: str,
) -> None:
    """Kiểm tra phân dải SAFE / WARNING / HIGH_RISK_BROKE và Strategy tương ứng."""
    ref = date(2026, 11, 15)
    n_anom = 2 if expected_band == RiskLevel.HIGH_RISK_BROKE else (1 if expected_band == RiskLevel.WARNING else 0)
    records = _make_month_expenses(
        month_day=ref,
        essential_total=spent_ess_total,
        non_essential_total=non_ess_total,
        n_tx=20,
        n_anomalies=n_anom,
    )
    res = FinancialHealthScorer(
        reference_date=ref,
        monthly_budget_limit=Decimal("4500000"),
        income_mtd=Decimal("4500000"),
        days_until_exhaustion=days_left,
        remaining_days_in_month=16,
        burn_status=burn_status,
        recommended_daily_limit=Decimal("100000"),
    ).analyze(records)

    assert res.risk_level == expected_band
    assert res.saving_recommendation["strategy_mode"] == expected_mode
