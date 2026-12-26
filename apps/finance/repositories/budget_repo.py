"""
Budget & Alert Repository (Data Access Layer).
Handles ORM queries for MonthlyBudget, ExpenseCategory, RecurringBill, and BudgetAlertLog.
"""
from datetime import date, datetime, time
from decimal import Decimal
from typing import Optional
from uuid import UUID
from django.db.models import Q, QuerySet, Sum
from django.utils import timezone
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

    def get_user_alert_for_update(self, user_id: UUID | str, alert_id: UUID | str):
        return (
            BudgetAlertLog.objects.select_for_update()
            .filter(id=alert_id, user_id=user_id, is_deleted=False)
            .first()
        )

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

    def get_fixed_category_ids(self, *, user_id: UUID | str) -> frozenset[str]:
        """Lấy tập ID danh mục gắn với `RecurringBill` đang hoạt động của riêng user."""
        category_ids = (
            RecurringBill.objects.filter(
                user_id=user_id,
                is_active=True,
                is_deleted=False,
                category_id__isnull=False,
            )
            .values_list("category_id", flat=True)
            .distinct()
        )
        return frozenset(str(cid) for cid in category_ids)

    def get_pending_fixed_bills_total(
        self, *, user_id: UUID | str, reference_date: date
    ) -> Decimal:
        """Tính tổng tiền các hóa đơn định kỳ chưa trả trong kỳ, có `due_day` từ hôm nay đến cuối tháng.

        Hóa đơn `PAID` ở kỳ trước cũng được tính, vì sang kỳ mới sinh viên phải trả lại
        (cùng quy tắc kỳ tháng / quý / nửa năm với `TransactionService.pay_recurring_bill`).
        """
        unpaid = Q(status=RecurringBill.BillStatus.PENDING)
        for frequency, months in (
            (RecurringBill.Frequency.MONTHLY, 1),
            (RecurringBill.Frequency.QUARTERLY, 3),
            (RecurringBill.Frequency.SEMESTER, 6),
        ):
            first_month = (reference_date.month - 1) // months * months + 1
            period_start = datetime.combine(
                date(reference_date.year, first_month, 1),
                time.min,
                tzinfo=timezone.get_current_timezone(),
            )
            unpaid |= Q(
                status=RecurringBill.BillStatus.PAID,
                frequency=frequency,
                last_paid_at__lt=period_start,
            )
        agg = RecurringBill.objects.filter(
            unpaid,
            user_id=user_id,
            is_active=True,
            is_deleted=False,
            due_day__gte=reference_date.day,
        ).aggregate(total=Sum("amount"))
        return agg["total"] or Decimal("0.00")

    def get_month_budget_limit(
        self, *, user_id: UUID | str, month: int, year: int
    ) -> Optional[Decimal]:
        """Lấy hạn mức ngân sách tháng của user (ưu tiên ngân sách tổng `category=None`, trả `None` nếu chưa đặt)."""
        base_qs = self.get_queryset().filter(user_id=user_id, month=month, year=year)
        overall = base_qs.filter(category__isnull=True).first()
        if overall is not None:
            return overall.allocated_amount
        agg = base_qs.aggregate(total=Sum("allocated_amount"))
        return agg["total"]

    def create_anomaly_alert_if_absent(
        self,
        *,
        user_id: UUID | str,
        transaction_id: UUID | str,
        message: str,
        budget_id: Optional[UUID | str] = None,
    ) -> tuple[BudgetAlertLog, bool]:
        """Tạo cảnh báo `ANOMALY` gắn `transaction_id` nếu chưa tồn tại (hỗ trợ idempotent scan)."""
        existing = BudgetAlertLog.objects.filter(
            user_id=user_id,
            transaction_id=transaction_id,
            alert_type=BudgetAlertLog.AlertType.ANOMALY,
            is_deleted=False,
        ).first()
        if existing is not None:
            return existing, False
        created = self.create_alert(
            user_id=user_id,
            alert_type=BudgetAlertLog.AlertType.ANOMALY,
            message=message,
            budget_id=budget_id,
            transaction_id=transaction_id,
        )
        return created, True

