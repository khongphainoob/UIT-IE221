"""Quản lý hạn mức tháng và đồng bộ số tiền đã chi từ giao dịch."""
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
    """Điều phối việc lập ngân sách. BudgetAlertService quyết định khi nào ghi cảnh báo."""

    def __init__(
        self,
        budget_repo: BudgetRepository | None = None,
        transaction_repo: TransactionRepository | None = None,
        alert_service: BudgetAlertService | None = None,
    ):
        self.budget_repo = budget_repo or BudgetRepository()
        self.transaction_repo = transaction_repo or TransactionRepository()
        self.alert_service = alert_service or BudgetAlertService(self.budget_repo)

    def _calculate_spent(self, budget: MonthlyBudget) -> Decimal:
        """Danh mục trống nghĩa là cộng mọi khoản chi của người dùng trong tháng."""
        return self.transaction_repo.get_monthly_expense_sum(
            user_id=budget.user_id,
            month=budget.month,
            year=budget.year,
            category_id=budget.category_id,
        )

    def list_user_budgets(
        self,
        user_id: UUID | str,
        month: Optional[int] = None,
        year: Optional[int] = None,
        category_id: Optional[UUID | str] = None,
    ):
        # Khi xem, tính lại để hiển thị số mới nhất mà không ghi vào cơ sở dữ liệu.
        budgets = list(self.budget_repo.get_user_budgets(
            user_id=user_id, month=month, year=year, category_id=category_id
        ))
        for budget in budgets:
            budget.spent_amount = self._calculate_spent(budget)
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

        # Có thể sinh viên đã chi tiền trước khi lập ngân sách.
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
        # Lưu cấu hình cũ vì chỉ cần hạ hạn mức cũng có thể phát sinh cảnh báo.
        previous_spent = budget.spent_amount
        previous_allocated = budget.allocated_amount
        previous_threshold_pct = budget.alert_threshold_pct
        budget.spent_amount = self._calculate_spent(budget)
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
        today = timezone.localdate()
        month = target_month or today.month
        year = target_year or today.year
        sources = self._previous_budgets(user_id, month, year)
        if self.budget_repo.target_period_has_budgets(user_id, month, year):
            raise BusinessLogicException("Tháng đích đã có ngân sách; không thể sao chép đè.")

        cloned = []
        for source in sources:
            # Chỉ sao chép cấu hình. create_budget tính lại chi tiêu của tháng đích.
            config = {
                "category": source.category,
                "month": month,
                "year": year,
                "allocated_amount": source.allocated_amount,
                "alert_threshold_pct": source.alert_threshold_pct,
            }
            cloned.append(self.create_budget(user_id=user_id, validated_data=config))
        return cloned

    def _previous_budgets(self, user_id, month: int, year: int) -> list[MonthlyBudget]:
        """Tháng 1 lấy cấu hình từ tháng 12 của năm trước."""
        previous_month, previous_year = (12, year - 1) if month == 1 else (month - 1, year)
        budgets = list(self.budget_repo.get_user_budgets(
            user_id=user_id, month=previous_month, year=previous_year
        ))
        if not budgets:
            raise BusinessLogicException(
                f"Không tìm thấy cấu hình ngân sách tháng {previous_month}/{previous_year} để sao chép."
            )
        return budgets

    @transaction.atomic
    def sync_budgets_on_expense(
        self, expense_tx: ExpenseTransaction
    ) -> List[BudgetAlertLog]:
        # Một khoản chi có thể tính vào cả ngân sách tổng và ngân sách danh mục.
        tx_date = timezone.localtime(expense_tx.transaction_date)
        matching_budgets = self.budget_repo.find_matching_budgets(
            user_id=expense_tx.user_id,
            month=tx_date.month,
            year=tx_date.year,
            category_id=expense_tx.category_id,
        )

        generated_alerts = []
        for budget in matching_budgets:
            alerts = self._sync_budget(budget, transaction_id=expense_tx.id)
            generated_alerts.extend(alerts)
        return generated_alerts

    @transaction.atomic
    def recalculate_period_budgets(self, user_id, month, year) -> None:
        """Khi sửa hoặc xóa giao dịch, tính lại cả kỳ vì danh mục có thể đã đổi."""
        for budget in self.budget_repo.get_period_budgets_for_update(user_id, month, year):
            self._sync_budget(budget)

    def _sync_budget(
        self, budget: MonthlyBudget, transaction_id: UUID | str | None = None
    ) -> list[BudgetAlertLog]:
        """Cập nhật ngân sách đã khóa và so sánh với số chi trước khi cập nhật."""
        previous_spent = budget.spent_amount
        budget.spent_amount = self._calculate_spent(budget)
        budget.save(update_fields=["spent_amount", "updated_at"])
        return self.alert_service.evaluate_transition(
            budget,
            previous_spent=previous_spent,
            previous_allocated=budget.allocated_amount,
            transaction_id=transaction_id,
        )
