"""
Budget Service (Business Logic Layer).
Handles monthly budget allocation, cloning previous month's budgets,
threshold checks (WARNING_80, CRITICAL/EXCEEDED), and alert management.
"""
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID
from django.db import IntegrityError, transaction
from django.utils import timezone
from apps.finance.models import BudgetAlertLog, ExpenseTransaction, MonthlyBudget
from apps.finance.repositories.budget_repo import BudgetRepository
from apps.finance.repositories.transaction_repo import TransactionRepository
from apps.finance.services.budget_alert_service import BudgetAlertService
from core.exceptions import BusinessLogicException


class BudgetService:
    """Business Logic Service for MonthlyBudget and BudgetAlertLog."""

    def __init__(
        self,
        budget_repo: BudgetRepository | None = None,
        transaction_repo: TransactionRepository | None = None,
        alert_service: BudgetAlertService | None = None,
    ):
        self.budget_repo = budget_repo or BudgetRepository()
        self.transaction_repo = transaction_repo or TransactionRepository()
        self.alert_service = alert_service or BudgetAlertService(self.budget_repo)

    def list_user_budgets(
        self,
        user_id: UUID | str,
        month: Optional[int] = None,
        year: Optional[int] = None,
        category_id: Optional[UUID | str] = None,
    ):
        budgets = list(self.budget_repo.get_user_budgets(
            user_id=user_id, month=month, year=year, category_id=category_id
        ))
        for budget in budgets:
            budget.spent_amount = self.transaction_repo.get_monthly_expense_sum(
                user_id=user_id, month=budget.month, year=budget.year,
                category_id=budget.category_id,
            )
        return budgets

    @transaction.atomic
    def create_budget(
        self, user_id: UUID | str, validated_data: Dict[str, Any]
    ) -> MonthlyBudget:
        month = validated_data["month"]
        year = validated_data["year"]
        category = validated_data.get("category")
        allocated_amount = validated_data["allocated_amount"]
        alert_threshold_pct = validated_data.get("alert_threshold_pct", 80)

        category_id = category.id if category else None
        if self.budget_repo.find_period_budget(user_id, month, year, category_id):
            raise BusinessLogicException("Ngân sách tháng và danh mục này đã tồn tại.")

        current_spent = self.transaction_repo.get_monthly_expense_sum(
            user_id=user_id, month=month, year=year, category_id=category_id
        )

        try:
            budget = self.budget_repo.create(
                user_id=user_id, category=category, month=month, year=year,
                allocated_amount=allocated_amount, spent_amount=current_spent,
                alert_threshold_pct=alert_threshold_pct,
            )
        except IntegrityError as exc:
            raise BusinessLogicException("Ngân sách tháng và danh mục này đã tồn tại.") from exc

        self.alert_service.evaluate_transition(
            budget, previous_spent=Decimal("0"),
            previous_allocated=budget.allocated_amount,
        )
        return budget

    @transaction.atomic
    def update_budget_by_id(
        self,
        user_id: UUID | str,
        budget_id: UUID | str,
        validated_data: Dict[str, Any],
    ) -> MonthlyBudget:
        budget = self.budget_repo.get_user_budget_for_update(user_id, budget_id)
        if set(validated_data) - {"allocated_amount", "alert_threshold_pct"}:
            raise BusinessLogicException("Chỉ được cập nhật hạn mức và ngưỡng cảnh báo.")
        previous_spent = budget.spent_amount
        previous_allocated = budget.allocated_amount
        previous_threshold_pct = budget.alert_threshold_pct
        budget.spent_amount = self.transaction_repo.get_monthly_expense_sum(
            user_id=user_id, month=budget.month, year=budget.year,
            category_id=budget.category_id,
        )
        budget = self.budget_repo.update(budget, **validated_data)
        self.alert_service.evaluate_transition(
            budget, previous_spent=previous_spent,
            previous_allocated=previous_allocated,
            previous_threshold_pct=previous_threshold_pct,
        )
        return budget

    @transaction.atomic
    def delete_budget_by_id(self, user_id: UUID | str, budget_id: UUID | str) -> None:
        budget = self.budget_repo.get_by_id(record_id=budget_id, user_id=user_id)
        self.budget_repo.soft_delete(budget)

    @transaction.atomic
    def clone_previous_month_budgets(
        self,
        user_id: UUID | str,
        target_month: Optional[int] = None,
        target_year: Optional[int] = None,
    ) -> List[MonthlyBudget]:
        """
        Sao chép cấu hình hạn mức ngân sách của tháng trước sang tháng mới (`target_month`/`target_year`).
        """
        now = timezone.localtime(timezone.now())
        t_month = target_month or now.month
        t_year = target_year or now.year

        if t_month == 1:
            prev_month, prev_year = 12, t_year - 1
        else:
            prev_month, prev_year = t_month - 1, t_year

        prev_budgets = list(
            self.budget_repo.get_user_budgets(
                user_id=user_id, month=prev_month, year=prev_year
            )
        )
        if not prev_budgets:
            raise BusinessLogicException(
                f"Không tìm thấy cấu hình ngân sách tháng {prev_month}/{prev_year} để sao chép."
            )

        if self.budget_repo.target_period_has_budgets(user_id, t_month, t_year):
            raise BusinessLogicException("Tháng đích đã có ngân sách; không thể sao chép đè.")

        cloned: List[MonthlyBudget] = []
        for pb in prev_budgets:
            budget = self.create_budget(
                user_id=user_id,
                validated_data={
                    "category": pb.category,
                    "month": t_month,
                    "year": t_year,
                    "allocated_amount": pb.allocated_amount,
                    "alert_threshold_pct": pb.alert_threshold_pct,
                },
            )
            cloned.append(budget)
        return cloned

    @transaction.atomic
    def sync_budgets_on_expense(
        self, expense_tx: ExpenseTransaction
    ) -> List[BudgetAlertLog]:
        tx_date = timezone.localtime(expense_tx.transaction_date)
        matching_budgets = self.budget_repo.find_matching_budgets(
            user_id=expense_tx.user_id,
            month=tx_date.month,
            year=tx_date.year,
            category_id=expense_tx.category_id,
        )

        generated_alerts: List[BudgetAlertLog] = []
        for budget in matching_budgets:
            previous_spent = budget.spent_amount
            budget.spent_amount = self.transaction_repo.get_monthly_expense_sum(
                user_id=expense_tx.user_id,
                month=tx_date.month,
                year=tx_date.year,
                category_id=budget.category_id,
            )
            budget.save(update_fields=["spent_amount", "updated_at"])
            generated_alerts.extend(self.alert_service.evaluate_transition(
                budget, previous_spent=previous_spent,
                previous_allocated=budget.allocated_amount,
                transaction_id=expense_tx.id,
            ))

        return generated_alerts

    @transaction.atomic
    def recalculate_period_budgets(self, user_id, month, year) -> None:
        for budget in self.budget_repo.get_user_budgets(user_id, month, year).select_for_update(of=("self",)):
            previous_spent = budget.spent_amount
            budget.spent_amount = self.transaction_repo.get_monthly_expense_sum(
                user_id=user_id, month=month, year=year, category_id=budget.category_id,
            )
            budget.save(update_fields=["spent_amount", "updated_at"])
            self.alert_service.evaluate_transition(
                budget, previous_spent=previous_spent,
                previous_allocated=budget.allocated_amount,
            )
