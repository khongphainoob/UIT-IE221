"""
Budget & Alert Repository (Data Access Layer).
Handles ORM queries for MonthlyBudget, ExpenseCategory, RecurringBill, and BudgetAlertLog.
"""
from typing import Optional
from uuid import UUID
from django.db.models import Q, QuerySet
from apps.finance.models import (
    BudgetAlertLog,
    ExpenseCategory,
    MonthlyBudget,
    RecurringBill,
)
from core.exceptions import ResourceNotFoundException
from core.repositories import BaseRepository


class BudgetRepository(BaseRepository[MonthlyBudget]):
    """Data Access Layer for MonthlyBudget and related budget entities."""

    model_class = MonthlyBudget

    def find_period_budget(self, user_id, month, year, category_id=None):
        return self.get_queryset().filter(
            user_id=user_id, month=month, year=year, category_id=category_id
        ).first()

    def target_period_has_budgets(self, user_id, month, year):
        return self.get_queryset().filter(user_id=user_id, month=month, year=year).exists()

    def get_user_budgets(
        self,
        user_id: UUID | str,
        month: Optional[int] = None,
        year: Optional[int] = None,
        category_id: Optional[UUID | str] = None,
    ) -> QuerySet[MonthlyBudget]:
        qs = self.get_queryset().select_related("category").filter(user_id=user_id)
        if month:
            qs = qs.filter(month=month)
        if year:
            qs = qs.filter(year=year)
        if category_id:
            qs = qs.filter(category_id=category_id)
        return qs.order_by("-year", "-month")

    def find_matching_budgets(
        self, user_id: UUID | str, month: int, year: int, category_id: Optional[UUID | str] = None
    ) -> QuerySet[MonthlyBudget]:
        """
        Find both the overall monthly budget (category=None) and the specific category budget
        for a given (user, month, year).
        """
        condition = Q(category__isnull=True)
        if category_id:
            condition |= Q(category_id=category_id)
        return self.get_period_budgets_for_update(user_id, month, year).filter(condition)

    def get_period_budgets_for_update(
        self, user_id: UUID | str, month: int, year: int
    ) -> QuerySet[MonthlyBudget]:
        return (
            self.get_queryset()
            .filter(user_id=user_id, month=month, year=year)
            .order_by("pk")
            .select_for_update()
        )

    def get_user_budget_for_update(
        self, user_id: UUID | str, budget_id: UUID | str
    ) -> MonthlyBudget:
        budget = self.get_queryset().select_for_update().filter(
            id=budget_id, user_id=user_id
        ).first()
        if budget is None:
            raise ResourceNotFoundException(f"Không tìm thấy MonthlyBudget với ID={budget_id}.")
        return budget

    def get_available_categories(self, user_id: UUID | str) -> QuerySet[ExpenseCategory]:
        """Return system-wide categories (user=None) plus custom categories of this student."""
        return ExpenseCategory.objects.filter(
            Q(user__isnull=True) | Q(user_id=user_id),
            is_deleted=False,
        ).order_by("category_type", "name")

    def get_user_alerts(self, user_id: UUID | str) -> QuerySet[BudgetAlertLog]:
        """Return budget and anomaly alerts for the student."""
        return (
            BudgetAlertLog.objects.select_related("budget", "transaction")
            .filter(user_id=user_id, is_deleted=False)
            .order_by("-created_at")
        )

    def get_user_alert_for_update(self, user_id, alert_id):
        return BudgetAlertLog.objects.select_for_update().filter(
            id=alert_id, user_id=user_id
        ).first()

    def create_alert(
        self,
        user_id: UUID | str,
        alert_type: str,
        message: str,
        budget_id: Optional[UUID | str] = None,
        transaction_id: Optional[UUID | str] = None,
    ) -> BudgetAlertLog:
        """Create a new BudgetAlertLog entry."""
        return BudgetAlertLog.objects.create(
            user_id=user_id,
            alert_type=alert_type,
            message=message,
            budget_id=budget_id,
            transaction_id=transaction_id,
        )

    def get_active_recurring_bills(self, user_id: UUID | str) -> QuerySet[RecurringBill]:
        """Return active recurring bills for the student."""
        return RecurringBill.objects.select_related("wallet", "category").filter(
            user_id=user_id, is_active=True, is_deleted=False
        )

