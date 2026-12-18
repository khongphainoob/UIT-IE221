"""Threshold crossing and alert history for monthly budgets."""

from decimal import Decimal
from typing import Optional
from uuid import UUID

from django.db import transaction

from apps.finance.models import BudgetAlertLog, MonthlyBudget
from apps.finance.repositories.budget_repo import BudgetRepository
from core.exceptions import ResourceNotFoundException


class BudgetAlertService:
    """Log each upward threshold crossing once per budget state transition."""

    def __init__(self, budget_repo: BudgetRepository | None = None):
        self.budget_repo = budget_repo or BudgetRepository()

    @staticmethod
    def usage_pct(spent: Decimal, allocated: Decimal) -> Decimal:
        if allocated <= 0:
            return Decimal("0")
        return spent * Decimal("100") / allocated

    def evaluate_transition(
        self,
        budget: MonthlyBudget,
        previous_spent: Decimal,
        previous_allocated: Decimal,
        transaction_id: Optional[UUID | str] = None,
        previous_threshold_pct: Optional[int] = None,
    ) -> list[BudgetAlertLog]:
        before = self.usage_pct(previous_spent, previous_allocated)
        after = self.usage_pct(budget.spent_amount, budget.allocated_amount)
        threshold = Decimal(budget.alert_threshold_pct)
        previous_threshold = Decimal(
            previous_threshold_pct if previous_threshold_pct is not None
            else budget.alert_threshold_pct
        )
        category_name = budget.category.name if budget.category else "Tổng chi tiêu tháng"
        context = f"'{category_name}' ({budget.month}/{budget.year})"
        alerts = []

        if threshold < Decimal("100") and before < previous_threshold and after >= threshold:
            alerts.append(self.budget_repo.create_alert(
                user_id=budget.user_id, budget_id=budget.id,
                transaction_id=transaction_id,
                alert_type=BudgetAlertLog.AlertType.WARNING_80,
                message=(
                    f"[CẢNH BÁO {budget.alert_threshold_pct}%] Ngân sách {context} "
                    f"đã chạm ngưỡng: {budget.spent_amount:,.0f}/"
                    f"{budget.allocated_amount:,.0f} VNĐ ({after:.1f}%)."
                ),
            ))

        if before < Decimal("100") <= after:
            alerts.append(self.budget_repo.create_alert(
                user_id=budget.user_id, budget_id=budget.id,
                transaction_id=transaction_id,
                alert_type=BudgetAlertLog.AlertType.CRITICAL,
                message=(
                    f"[BÁO ĐỘNG ĐỎ] Ngân sách {context} đã chạm hoặc vượt "
                    f"hạn mức: {budget.spent_amount:,.0f}/"
                    f"{budget.allocated_amount:,.0f} VNĐ ({after:.1f}%)."
                ),
            ))

        return alerts

    def list_user_alerts(self, user_id: UUID | str):
        return self.budget_repo.get_user_alerts(user_id)

    @transaction.atomic
    def mark_alert_as_read(self, user_id: UUID | str, alert_id: UUID | str) -> BudgetAlertLog:
        alert = self.budget_repo.get_user_alert_for_update(user_id, alert_id)
        if alert is None:
            raise ResourceNotFoundException(f"Không tìm thấy cảnh báo với ID={alert_id}.")
        if not alert.is_read:
            alert.is_read = True
            alert.save(update_fields=["is_read", "updated_at"])
        return alert
