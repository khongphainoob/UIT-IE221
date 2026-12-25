"""
Transaction Service (Business Logic Layer).
Coordinates atomic balance deduction/addition, SpendingAnomalyDetector evaluation,
Budget threshold synchronization, transaction updates/soft-deletes, and RecurringBill payments.
"""
from decimal import Decimal
from typing import Any, Dict, Optional
from uuid import UUID
from django.db import transaction
from django.utils import timezone
from apps.finance.engines.anomaly_engine import SpendingAnomalyDetector
from apps.finance.engines.contracts import VN_TZ
from apps.finance.models import BudgetAlertLog, ExpenseTransaction, RecurringBill
from apps.finance.repositories.budget_repo import BudgetRepository
from apps.finance.repositories.transaction_repo import TransactionRepository
from apps.finance.repositories.wallet_repo import WalletRepository
from apps.finance.services.budget_service import BudgetService
from core.exceptions import (
    BusinessLogicException,
    InsufficientBalanceException,
    ResourceNotFoundException,
)


class TransactionService:
    """
    Business Logic Service for ExpenseTransaction & RecurringBill payment execution.
    Ensures ACID financial consistency via `@transaction.atomic`.
    """

    def __init__(
        self,
        transaction_repo: TransactionRepository | None = None,
        wallet_repo: WalletRepository | None = None,
        budget_repo: BudgetRepository | None = None,
        budget_service: BudgetService | None = None,
    ):
        self.transaction_repo = transaction_repo or TransactionRepository()
        self.wallet_repo = wallet_repo or WalletRepository()
        self.budget_repo = budget_repo or BudgetRepository()
        self.budget_service = budget_service or BudgetService(
            budget_repo=self.budget_repo, transaction_repo=self.transaction_repo
        )

    def list_user_transactions(self, user_id: UUID | str, **filters: Any):
        return self.transaction_repo.get_user_transactions(user_id=user_id, **filters)

    @transaction.atomic
    def record_transaction(
        self, user_id: UUID | str, validated_data: Dict[str, Any]
    ) -> ExpenseTransaction:
        """
        Ghi nhận một giao dịch mới (EXPENSE hoặc INCOME):
        1. Khóa bản ghi Ví (`select_for_update`) và kiểm tra/cập nhật số dư.
        2. Chạy `SpendingAnomalyDetector` nếu là khoản chi (`EXPENSE`) để gắn cờ `is_anomaly`.
        3. Lưu giao dịch vào Database.
        4. Đồng bộ `MonthlyBudget` và tạo `BudgetAlertLog` nếu phát hiện bất thường hoặc vượt ngân sách.
        """
        wallet_obj = validated_data["wallet"]
        tx_type = validated_data.get(
            "transaction_type", ExpenseTransaction.TransactionType.EXPENSE
        )
        if tx_type == ExpenseTransaction.TransactionType.TRANSFER:
            raise BusinessLogicException(
                "Chuyển tiền giữa hai ví phải dùng API /wallets/transfer/."
            )
        amount: Decimal = validated_data["amount"]
        tx_date = validated_data.get("transaction_date") or timezone.now()
        category = validated_data.get("category")
        note = validated_data.get("note", "")

        locked_wallet = self.wallet_repo.get_user_wallet_by_id(
            user_id=user_id, wallet_id=wallet_obj.id, for_update=True
        )

        is_anomaly = False
        anomaly_score = 0.0
        anomaly_reason: str | None = None
        detector_version: str = SpendingAnomalyDetector.version

        if tx_type == ExpenseTransaction.TransactionType.EXPENSE:
            if locked_wallet.balance < amount:
                raise InsufficientBalanceException(
                    f"Số dư ví '{locked_wallet.name}' ({locked_wallet.balance:,.0f} VNĐ) "
                    f"không đủ để chi tiêu {amount:,.0f} VNĐ."
                )
            historical_records = self.transaction_repo.get_expense_history(
                user_id=user_id, tz=VN_TZ
            )
            fixed_category_ids = self.budget_repo.get_fixed_category_ids(user_id=user_id)
            local_tx_date = (
                timezone.localdate(tx_date, timezone=VN_TZ)
                if timezone.is_aware(tx_date)
                else tx_date.date()
            )
            detector = SpendingAnomalyDetector(
                reference_date=local_tx_date,
                tz=VN_TZ,
                fixed_category_ids=fixed_category_ids,
            )
            candidate = {
                "id": "pending-candidate",
                "amount": amount,
                "transaction_date": tx_date,
                "category_id": str(category.id) if category else "UNCATEGORIZED",
                "category__name": category.name if category else "UNCATEGORIZED",
            }
            eval_res = detector.evaluate_candidate(historical_records, candidate)
            is_anomaly = eval_res.is_anomaly
            anomaly_score = eval_res.anomaly_score
            anomaly_reason = eval_res.reason
            detector_version = detector.version
            locked_wallet.balance -= amount
        elif tx_type == ExpenseTransaction.TransactionType.INCOME:
            locked_wallet.balance += amount

        locked_wallet.save(update_fields=["balance", "updated_at"])

        tx_instance = self.transaction_repo.create(
            user_id=user_id,
            wallet=locked_wallet,
            category=category,
            transaction_type=tx_type,
            amount=amount,
            transaction_date=tx_date,
            note=note,
            is_anomaly=is_anomaly,
            anomaly_score=anomaly_score,
        )

        if tx_type == ExpenseTransaction.TransactionType.EXPENSE:
            self.budget_service.sync_budgets_on_expense(expense_tx=tx_instance)
            if is_anomaly:
                reason_text = anomaly_reason or (
                    f"Khoản chi {amount:,.0f} VNĐ ({note or 'Không ghi chú'}) "
                    f"vượt ngưỡng phân phối danh mục (M={anomaly_score:.2f})."
                )
                self.budget_repo.create_alert(
                    user_id=user_id,
                    transaction_id=tx_instance.id,
                    alert_type=BudgetAlertLog.AlertType.ANOMALY,
                    message=f"[PHÁT HIỆN BẤT THƯỜNG v{detector_version}] {reason_text}",
                )

        return tx_instance

    @transaction.atomic
    def update_transaction(
        self,
        user_id: UUID | str,
        transaction_id: UUID | str,
        validated_data: Dict[str, Any],
    ) -> ExpenseTransaction:
        """
        Cập nhật số tiền / ghi chú / danh mục giao dịch và đồng bộ lại số dư ví một cách nguyên tử.
        """
        tx_instance = self.transaction_repo.get_user_transaction_for_update(
            user_id, transaction_id
        )
        old_local_date = timezone.localdate(tx_instance.transaction_date)
        locked_wallet = self.wallet_repo.get_user_wallet_by_id(
            user_id=user_id, wallet_id=tx_instance.wallet_id, for_update=True
        )

        old_amount = tx_instance.amount
        new_amount = validated_data.get("amount", old_amount)
        diff = new_amount - old_amount

        # Bản ghi TRANSFER chỉ lưu ví nguồn nên không thể bù trừ số dư cho cả hai ví.
        if (
            tx_instance.transaction_type == ExpenseTransaction.TransactionType.TRANSFER
            and diff != Decimal("0.00")
        ):
            raise BusinessLogicException(
                "Không thể sửa số tiền của giao dịch chuyển ví. Hãy chuyển ngược lại rồi tạo giao dịch mới."
            )

        if diff != Decimal("0.00"):
            if tx_instance.transaction_type == ExpenseTransaction.TransactionType.EXPENSE:
                if diff > Decimal("0.00") and locked_wallet.balance < diff:
                    raise InsufficientBalanceException(
                        "Số dư ví không đủ để tăng giá trị khoản chi tiêu này."
                    )
                locked_wallet.balance -= diff
            elif tx_instance.transaction_type == ExpenseTransaction.TransactionType.INCOME:
                if diff < Decimal("0.00") and locked_wallet.balance < abs(diff):
                    raise InsufficientBalanceException(
                        "Số dư ví hiện tại không đủ để giảm khoản thu này."
                    )
                locked_wallet.balance += diff
            locked_wallet.save(update_fields=["balance", "updated_at"])

        for field in ("amount", "note", "category", "transaction_date"):
            if field in validated_data:
                setattr(tx_instance, field, validated_data[field])
        tx_instance.save()
        if tx_instance.transaction_type == ExpenseTransaction.TransactionType.EXPENSE:
            new_local_date = timezone.localdate(tx_instance.transaction_date)
            periods = {
                (old_local_date.year, old_local_date.month),
                (new_local_date.year, new_local_date.month),
            }
            for year, month in sorted(periods):
                self.budget_service.recalculate_period_budgets(user_id, month, year)
        return tx_instance

    @transaction.atomic
    def delete_transaction(self, user_id: UUID | str, transaction_id: UUID | str) -> None:
        """
        Xóa mềm (Soft Delete) giao dịch và hoàn trả lại số dư ví tương ứng.
        """
        tx_instance = self.transaction_repo.get_user_transaction_for_update(
            user_id, transaction_id
        )
        if tx_instance.transaction_type == ExpenseTransaction.TransactionType.TRANSFER:
            raise BusinessLogicException(
                "Không thể xóa giao dịch chuyển ví. Hãy chuyển ngược lại để hoàn tiền."
            )
        locked_wallet = self.wallet_repo.get_user_wallet_by_id(
            user_id=user_id, wallet_id=tx_instance.wallet_id, for_update=True
        )

        if tx_instance.transaction_type == ExpenseTransaction.TransactionType.EXPENSE:
            locked_wallet.balance += tx_instance.amount
        elif tx_instance.transaction_type == ExpenseTransaction.TransactionType.INCOME:
            if locked_wallet.balance < tx_instance.amount:
                raise InsufficientBalanceException(
                    "Không thể xóa khoản thu vì số dư ví hiện tại thấp hơn số tiền thu hồi."
                )
            locked_wallet.balance -= tx_instance.amount

        locked_wallet.save(update_fields=["balance", "updated_at"])
        self.transaction_repo.soft_delete(tx_instance)
        if tx_instance.transaction_type == ExpenseTransaction.TransactionType.EXPENSE:
            local_date = timezone.localdate(tx_instance.transaction_date)
            self.budget_service.recalculate_period_budgets(
                user_id, local_date.month, local_date.year
            )

    @transaction.atomic
    def pay_recurring_bill(
        self,
        user_id: UUID | str,
        bill_id: UUID | str,
        wallet_id: Optional[UUID | str] = None,
    ) -> Dict[str, Any]:
        """
        Kích hoạt thanh toán hóa đơn định kỳ KTX (Tiền phòng, Điện nước, 4G):
        - Trừ số dư ví được chọn (hoặc ví mặc định của hóa đơn)
        - Ghi nhận giao dịch `ExpenseTransaction`
        - Cập nhật trạng thái `RecurringBill.status = PAID` & `last_paid_at`
        """
        bill = (
            RecurringBill.objects.select_for_update()
            .filter(id=bill_id, user_id=user_id, is_deleted=False)
            .first()
        )
        if not bill:
            raise ResourceNotFoundException(
                f"Không tìm thấy hóa đơn định kỳ với ID={bill_id}."
            )

        paid_at = timezone.now()
        if bill.last_paid_at is not None:
            months_per_period = {
                RecurringBill.Frequency.MONTHLY: 1,
                RecurringBill.Frequency.QUARTERLY: 3,
                RecurringBill.Frequency.SEMESTER: 6,
            }[bill.frequency]
            current_date = timezone.localdate(paid_at)
            last_paid_date = timezone.localdate(bill.last_paid_at)
            current_period = (current_date.month - 1) // months_per_period
            last_paid_period = (last_paid_date.month - 1) // months_per_period
            if last_paid_date.year == current_date.year and last_paid_period == current_period:
                raise BusinessLogicException("Hóa đơn đã được thanh toán trong kỳ này.")

        target_wallet_id = wallet_id or bill.wallet_id
        if not target_wallet_id:
            raise BusinessLogicException(
                "Hóa đơn chưa gắn ví mặc định, vui lòng truyền `wallet_id` để thanh toán."
            )

        target_wallet = self.wallet_repo.get_user_wallet_by_id(
            user_id=user_id, wallet_id=target_wallet_id
        )

        tx = self.record_transaction(
            user_id=user_id,
            validated_data={
                "wallet": target_wallet,
                "category": bill.category,
                "transaction_type": ExpenseTransaction.TransactionType.EXPENSE,
                "amount": bill.amount,
                "transaction_date": paid_at,
                "note": f"[Thanh toán hóa đơn định kỳ] {bill.title}",
            },
        )

        bill.status = RecurringBill.BillStatus.PAID
        bill.last_paid_at = paid_at
        bill.save(update_fields=["status", "last_paid_at", "updated_at"])

        return {"bill": bill, "transaction": tx}
