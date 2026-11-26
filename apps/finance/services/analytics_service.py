"""Analytics Service (Business Logic / Orchestration Layer) cho Module 5.

Đóng vai trò cầu nối giữa tầng View (HTTP) với Repository (DB) và Engine (Python thuần):
- Lấy dữ liệu theo đúng `user_id` từ Repository (kiểu `Decimal`, datetime aware).
- Điều phối kết quả giữa các Engine (ví dụ truyền `days_until_exhaustion` từ `BurnRateResult`
  sang `FinancialHealthScorer` thay vì lồng engine bên trong engine).
- Đảm bảo thao tác ghi cờ anomaly + tạo `BudgetAlertLog` nằm trong `@transaction.atomic`
  và có tính idempotent (chỉ xử lý các `new_ids`).
"""
from __future__ import annotations

import calendar
import logging
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from apps.finance.engines.anomaly_engine import SpendingAnomalyDetector
from apps.finance.engines.burn_rate_engine import BurnRateForecaster, DEFAULT_LOOKBACK_DAYS
from apps.finance.engines.contracts import (
    AnomalyResult,
    BurnRateResult,
    HealthScoreResult,
    VN_TZ,
)
from apps.finance.engines.exceptions import InvalidEngineInputError
from apps.finance.engines.health_score import FinancialHealthScorer
from apps.finance.repositories.budget_repo import BudgetRepository
from apps.finance.repositories.transaction_repo import TransactionRepository
from apps.finance.repositories.wallet_repo import WalletRepository
from core.exceptions import DomainValidationException

logger = logging.getLogger("finance.analytics")


class AnalyticsService:
    """Service điều phối các bài toán phân tích tài chính của Module 5."""

    def __init__(
        self,
        transaction_repo: TransactionRepository | None = None,
        wallet_repo: WalletRepository | None = None,
        budget_repo: BudgetRepository | None = None,
    ) -> None:
        self.transaction_repo = transaction_repo or TransactionRepository()
        self.wallet_repo = wallet_repo or WalletRepository()
        self.budget_repo = budget_repo or BudgetRepository()

    def forecast_burn_rate(
        self,
        *,
        user_id: UUID | str,
        reference_date: date | None = None,
        lookback_days: int = DEFAULT_LOOKBACK_DAYS,
        safety_buffer: Decimal = Decimal("0"),
    ) -> BurnRateResult:
        """Dự báo tốc độ chi tiêu biến đổi & ngày cạn ví cho `user_id` tại `reference_date`."""
        ref_date = reference_date or timezone.localdate()
        window_start = ref_date - timedelta(days=lookback_days - 1)

        total_balance = self.wallet_repo.get_total_balance(user_id=user_id)
        fixed_category_ids = self.budget_repo.get_fixed_category_ids(user_id=user_id)
        pending_fixed_bills = self.budget_repo.get_pending_fixed_bills_total(
            user_id=user_id, reference_date=ref_date
        )
        expense_records = self.transaction_repo.get_expense_history(
            user_id=user_id,
            start=window_start,
            end=ref_date,
            tz=VN_TZ,
        )

        try:
            forecaster = BurnRateForecaster(
                reference_date=ref_date,
                tz=VN_TZ,
                current_balance=total_balance,
                pending_fixed_bills=pending_fixed_bills,
                fixed_category_ids=fixed_category_ids,
                lookback_days=lookback_days,
                safety_buffer=safety_buffer,
            )
            return forecaster.analyze(expense_records)
        except InvalidEngineInputError as exc:
            raise DomainValidationException(
                detail={"errors": exc.errors, "message": str(exc)}
            ) from exc

    def detect_anomalies(
        self,
        *,
        user_id: UUID | str,
        start_date: date | None = None,
        end_date: date | None = None,
        reference_date: date | None = None,
    ) -> AnomalyResult:
        """Phát hiện giao dịch bất thường (chỉ đọc, không ghi DB)."""
        ref_date = reference_date or end_date or timezone.localdate()
        effective_end = end_date or ref_date
        fixed_category_ids = self.budget_repo.get_fixed_category_ids(user_id=user_id)
        expense_records = self.transaction_repo.get_expense_history(
            user_id=user_id,
            start=start_date,
            end=effective_end,
            tz=VN_TZ,
        )
        try:
            detector = SpendingAnomalyDetector(
                reference_date=ref_date,
                tz=VN_TZ,
                fixed_category_ids=fixed_category_ids,
            )
            return detector.analyze(expense_records)
        except InvalidEngineInputError as exc:
            raise DomainValidationException(
                detail={"errors": exc.errors, "message": str(exc)}
            ) from exc

    @transaction.atomic
    def scan_anomalies(
        self,
        *,
        user_id: UUID | str,
        start_date: date | None = None,
        end_date: date | None = None,
        reference_date: date | None = None,
    ) -> tuple[AnomalyResult, list[str]]:
        """Quét giao dịch bất thường và lưu cờ `is_anomaly` + `BudgetAlertLog` một cách idempotent."""
        ref_date = reference_date or end_date or timezone.localdate()
        effective_end = end_date or ref_date
        fixed_category_ids = self.budget_repo.get_fixed_category_ids(user_id=user_id)
        expense_records = self.transaction_repo.get_expense_history(
            user_id=user_id,
            start=start_date,
            end=effective_end,
            tz=VN_TZ,
        )

        try:
            detector = SpendingAnomalyDetector(
                reference_date=ref_date,
                tz=VN_TZ,
                fixed_category_ids=fixed_category_ids,
            )
            result = detector.analyze(expense_records)
        except InvalidEngineInputError as exc:
            raise DomainValidationException(
                detail={"errors": exc.errors, "message": str(exc)}
            ) from exc

        already_flagged_ids = {
            str(row["id"]) for row in expense_records if bool(row.get("is_anomaly"))
        }
        findings_by_id = {finding.id: finding for finding in result.anomalies}
        new_ids = sorted(tid for tid in findings_by_id if tid not in already_flagged_ids)

        if new_ids:
            self.transaction_repo.bulk_update_anomaly_flags(
                user_id=user_id,
                score_by_tx_id={tid: findings_by_id[tid].anomaly_score for tid in new_ids},
            )
            for tid in new_ids:
                finding = findings_by_id[tid]
                self.budget_repo.create_anomaly_alert_if_absent(
                    user_id=user_id,
                    transaction_id=tid,
                    message=f"[CẢNH BÁO BẤT THƯỜNG v{result.meta.version}] {finding.reason}",
                )
                logger.info(
                    "anomaly_flagged",
                    extra={
                        "user_id": str(user_id),
                        "transaction_id": tid,
                        "robust_z": finding.robust_z,
                        "version": result.meta.version,
                    },
                )

        return result, new_ids

    def financial_health(
        self,
        *,
        user_id: UUID | str,
        reference_date: date | None = None,
        month: int | None = None,
        year: int | None = None,
    ) -> HealthScoreResult:
        """Tính điểm Sức khỏe Tài chính theo tháng (phối hợp BurnRateForecaster + FinancialHealthScorer)."""
        today = timezone.localdate()
        if reference_date is not None:
            ref_date = reference_date
        elif month is not None or year is not None:
            target_year = year or today.year
            target_month = month or today.month
            if target_year == today.year and target_month == today.month:
                ref_date = today
            else:
                _, last_day = calendar.monthrange(target_year, target_month)
                ref_date = date(target_year, target_month, last_day)
        else:
            ref_date = today

        burn_result = self.forecast_burn_rate(user_id=user_id, reference_date=ref_date)
        month_start = date(ref_date.year, ref_date.month, 1)
        month_expenses = self.transaction_repo.get_expense_history(
            user_id=user_id,
            start=month_start,
            end=ref_date,
            tz=VN_TZ,
        )
        monthly_budget_limit = self.budget_repo.get_month_budget_limit(
            user_id=user_id, month=ref_date.month, year=ref_date.year
        )
        income_mtd = self.transaction_repo.get_monthly_income_sum(
            user_id=user_id,
            month=ref_date.month,
            year=ref_date.year,
            end_date=ref_date,
            tz=VN_TZ,
        )

        try:
            scorer = FinancialHealthScorer(
                reference_date=ref_date,
                tz=VN_TZ,
                monthly_budget_limit=monthly_budget_limit,
                income_mtd=income_mtd if income_mtd > Decimal("0") else None,
                days_until_exhaustion=burn_result.days_until_exhaustion,
                remaining_days_in_month=burn_result.remaining_days_in_month,
                burn_status=burn_result.status,
                recommended_daily_limit=burn_result.recommended_daily_limit,
            )
            return scorer.analyze(month_expenses)
        except InvalidEngineInputError as exc:
            raise DomainValidationException(
                detail={"errors": exc.errors, "message": str(exc)}
            ) from exc
