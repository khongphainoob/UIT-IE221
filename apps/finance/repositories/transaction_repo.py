"""
Transaction Repository (Data Access Layer).
Handles optimized queries with `select_related`, advanced filtering, and DataFrame extraction.
"""
from datetime import date, datetime, time, tzinfo
from decimal import Decimal
from typing import Any, Dict, List, Mapping, Optional
from uuid import UUID
from zoneinfo import ZoneInfo
from django.db.models import Q, QuerySet, Sum
from django.utils import timezone
from apps.finance.models import ExpenseTransaction
from core.exceptions import ResourceNotFoundException
from core.repositories import BaseRepository

_DEFAULT_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


class TransactionRepository(BaseRepository[ExpenseTransaction]):
    """Data Access Layer for ExpenseTransaction model."""

    model_class = ExpenseTransaction

    def get_user_transaction_for_update(
        self, user_id: UUID | str, transaction_id: UUID | str
    ) -> ExpenseTransaction:
        record = self.get_queryset().select_for_update().filter(
            id=transaction_id, user_id=user_id
        ).first()
        if record is None:
            raise ResourceNotFoundException(
                f"Không tìm thấy ExpenseTransaction với ID={transaction_id}."
            )
        return record

    def get_user_transactions(
        self,
        user_id: UUID | str,
        wallet_id: Optional[UUID | str] = None,
        category_id: Optional[UUID | str] = None,
        transaction_type: Optional[str] = None,
        start_date: Optional[datetime | str] = None,
        end_date: Optional[datetime | str] = None,
        min_amount: Optional[Decimal | float | str] = None,
        max_amount: Optional[Decimal | float | str] = None,
        is_anomaly: Optional[bool] = None,
        search: Optional[str] = None,
    ) -> QuerySet[ExpenseTransaction]:
        """Return optimized queryset with `select_related` and advanced multi-criteria filtering."""
        qs = (
            self.get_queryset()
            .select_related("wallet", "category")
            .filter(user_id=user_id)
        )
        if wallet_id:
            qs = qs.filter(wallet_id=wallet_id)
        if category_id:
            qs = qs.filter(category_id=category_id)
        if transaction_type:
            qs = qs.filter(transaction_type=transaction_type)
        if start_date:
            qs = qs.filter(transaction_date__gte=start_date)
        if end_date:
            qs = qs.filter(transaction_date__lte=end_date)
        if min_amount is not None and min_amount != "":
            qs = qs.filter(amount__gte=Decimal(str(min_amount)))
        if max_amount is not None and max_amount != "":
            qs = qs.filter(amount__lte=Decimal(str(max_amount)))
        if is_anomaly is not None:
            qs = qs.filter(is_anomaly=is_anomaly)
        if search:
            qs = qs.filter(
                Q(note__icontains=search) | Q(category__name__icontains=search)
            )
        return qs.order_by("-transaction_date", "-created_at")

    def get_expense_records_for_analytics(
        self,
        *,
        user_id: UUID | str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """
        Fetch flat dictionaries of EXPENSE transactions for Pandas Analytics Engines (keyword-only `user_id`).
        """
        qs = self.get_user_transactions(
            user_id=user_id,
            transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
            start_date=start_date,
            end_date=end_date,
        )
        return list(
            qs.values(
                "id",
                "amount",
                "transaction_date",
                "category_id",
                "category__name",
                "category__is_essential",
                "wallet_id",
                "wallet__name",
                "note",
                "is_anomaly",
                "anomaly_score",
            )
        )

    def get_expense_history(
        self,
        *,
        user_id: UUID | str,
        start: date | datetime | None = None,
        end: date | datetime | None = None,
        tz: tzinfo = _DEFAULT_TZ,
    ) -> List[Dict[str, Any]]:
        """Lấy lịch sử chi tiêu (`EXPENSE`) theo đúng `user_id` (keyword-only bắt buộc) và khoảng ngày.

        Nếu `start`/`end` là `datetime.date`, tự quy đổi thành 00:00:00 đầu ngày `start`
        tới 23:59:59.999999 cuối ngày `end` theo múi giờ `tz` để không bỏ sót giao dịch trong ngày cuối.
        """
        start_dt: Optional[datetime]
        if isinstance(start, date) and not isinstance(start, datetime):
            start_dt = datetime.combine(start, time.min, tzinfo=tz)
        else:
            start_dt = start

        end_dt: Optional[datetime]
        if isinstance(end, date) and not isinstance(end, datetime):
            end_dt = datetime.combine(end, time.max, tzinfo=tz)
        else:
            end_dt = end

        qs = (
            self.get_queryset()
            .select_related("wallet", "category")
            .filter(
                user_id=user_id,
                transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
            )
        )
        if start_dt is not None:
            qs = qs.filter(transaction_date__gte=start_dt)
        if end_dt is not None:
            qs = qs.filter(transaction_date__lte=end_dt)

        return list(
            qs.order_by("transaction_date", "id").values(
                "id",
                "amount",
                "transaction_date",
                "category_id",
                "category__name",
                "category__is_essential",
                "wallet_id",
                "wallet__name",
                "note",
                "is_anomaly",
                "anomaly_score",
            )
        )

    def get_cashflow_history(
        self,
        *,
        user_id: UUID | str,
        start: date,
        tz: tzinfo = _DEFAULT_TZ,
    ) -> List[Dict[str, Any]]:
        """Lấy mọi khoản Thu (`INCOME`) và Chi (`EXPENSE`) từ đầu ngày `start` tới HIỆN TẠI của đúng `user_id`.

        Vì sao lấy tới hiện tại (không cắt ở `reference_date`): số dư ví là số dư hiện tại, nên cần
        cả giao dịch sau `reference_date` để dựng lại số dư tại ngày tham chiếu.
        Vì sao bỏ `TRANSFER`: chuyển khoản giữa 2 ví của cùng sinh viên không làm đổi tổng số dư.
        """
        start_dt = datetime.combine(start, time.min, tzinfo=tz)
        return list(
            self.get_queryset()
            .filter(
                user_id=user_id,
                transaction_type__in=(
                    ExpenseTransaction.TransactionType.INCOME,
                    ExpenseTransaction.TransactionType.EXPENSE,
                ),
                transaction_date__gte=start_dt,
            )
            .order_by("transaction_date", "id")
            .values("id", "amount", "transaction_date", "transaction_type", "category_id")
        )

    def get_monthly_expense_sum(
        self,
        user_id: UUID | str,
        month: int,
        year: int,
        category_id: Optional[UUID | str] = None,
    ) -> Decimal:
        """Aggregate total expense amount for a given user, month, year, and optional category."""
        qs = self.get_queryset().filter(
            user_id=user_id,
            transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
            transaction_date__month=month,
            transaction_date__year=year,
        )
        if category_id:
            qs = qs.filter(category_id=category_id)
        result = qs.aggregate(total=Sum("amount"))
        return result["total"] or Decimal("0.00")

    def get_monthly_income_sum(
        self,
        *,
        user_id: UUID | str,
        month: int,
        year: int,
        end_date: date | None = None,
        tz: tzinfo = _DEFAULT_TZ,
    ) -> Decimal:
        """Tổng thu nhập (`INCOME`) từ đầu tháng tới `end_date` của đúng `user_id` (keyword-only)."""
        start_dt = datetime(year, month, 1, 0, 0, 0, tzinfo=tz)
        qs = self.get_queryset().filter(
            user_id=user_id,
            transaction_type=ExpenseTransaction.TransactionType.INCOME,
            transaction_date__gte=start_dt,
        )
        if end_date is not None:
            end_dt = datetime.combine(end_date, time.max, tzinfo=tz)
            qs = qs.filter(transaction_date__lte=end_dt)
        else:
            qs = qs.filter(transaction_date__month=month, transaction_date__year=year)
        result = qs.aggregate(total=Sum("amount"))
        return result["total"] or Decimal("0.00")

    def bulk_update_anomaly_flags(
        self,
        *,
        user_id: UUID | str,
        score_by_tx_id: Mapping[str, float],
    ) -> int:
        """Cập nhật hàng loạt `is_anomaly=True` + `anomaly_score` và tự gán `updated_at` (Q8.4)."""
        if not score_by_tx_id:
            return 0
        txs = list(
            self.get_queryset()
            .select_for_update()
            .filter(user_id=user_id, id__in=list(score_by_tx_id.keys()))
        )
        now = timezone.now()
        for tx in txs:
            tx.is_anomaly = True
            tx.anomaly_score = float(score_by_tx_id[str(tx.id)])
            tx.updated_at = now
        if txs:
            # bulk_update bỏ qua save()/auto_now nên phải đưa updated_at vào danh sách fields.
            ExpenseTransaction.objects.bulk_update(
                txs, ["is_anomaly", "anomaly_score", "updated_at"]
            )
        return len(txs)
