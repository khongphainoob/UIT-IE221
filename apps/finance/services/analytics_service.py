"""Analytics Service (Business Logic / Orchestration Layer) cho Module 5.

Đóng vai trò cầu nối giữa tầng View (HTTP) với Repository (DB) và Engine (Python thuần):
- Lấy dữ liệu theo đúng `user_id` từ Repository (kiểu `Decimal`, datetime aware).
- Truyền tham số cấu hình và `reference_date` tường minh vào Engine.
- Dịch ngoại lệ thuần Python `InvalidEngineInputError` thành `DomainValidationException` (HTTP 400).
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from django.utils import timezone

from apps.finance.engines.burn_rate_engine import BurnRateForecaster, DEFAULT_LOOKBACK_DAYS
from apps.finance.engines.contracts import BurnRateResult, VN_TZ
from apps.finance.engines.exceptions import InvalidEngineInputError
from apps.finance.repositories.budget_repo import BudgetRepository
from apps.finance.repositories.transaction_repo import TransactionRepository
from apps.finance.repositories.wallet_repo import WalletRepository
from core.exceptions import DomainValidationException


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
