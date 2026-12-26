"""
Tests for Module 3 & 4 (transaction & budget_alert):
ExpenseTransaction CRUD, Soft Delete refund, Anomaly flagging, RecurringBill auto-pay,
budget reconciliation, duplicate payments, budget cloning, and alert mark-read.
"""
from datetime import datetime, timezone as datetime_timezone
from decimal import Decimal
import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from apps.finance.models import (
    BudgetAlertLog,
    ExpenseCategory,
    ExpenseTransaction,
    MonthlyBudget,
    RecurringBill,
    UserAccount,
    Wallet,
)
from apps.finance.repositories import BudgetRepository


@pytest.fixture
def other_student_assets(db):
    other = UserAccount.objects.create_user(
        email="22520888@gm.uit.edu.vn",
        password="Password@123",
        student_code="22520888",
        full_name="Sinh Viên Khác",
        role=UserAccount.Role.STUDENT,
    )
    wallet = Wallet.objects.create(
        user=other, name="Ví riêng của SV khác",
        wallet_type=Wallet.WalletType.CASH, balance=Decimal("300000.00"),
    )
    category = ExpenseCategory.objects.create(
        user=other, name="Danh mục riêng của SV khác",
        category_type=ExpenseCategory.CategoryType.EXPENSE,
    )
    return wallet, category


@pytest.mark.django_db
class TestTransactionsAndBudgets:
    def test_record_normal_expense_deducts_wallet_and_updates_budget(
        self, auth_client, student_user, sample_wallets, food_category
    ):
        cash, _ = sample_wallets
        now = timezone.now()
        local_date = timezone.localdate(now)
        ExpenseTransaction.objects.create(
            user=student_user,
            wallet=cash,
            category=food_category,
            amount=Decimal("380000.00"),
            transaction_date=now,
        )
        budget = MonthlyBudget.objects.create(
            user=student_user,
            category=food_category,
            month=local_date.month,
            year=local_date.year,
            allocated_amount=Decimal("500000.00"),
            spent_amount=Decimal("380000.00"),
        )

        payload = {
            "wallet": str(cash.id),
            "category": str(food_category.id),
            "transaction_type": "EXPENSE",
            "amount": "50000.00",
            "transaction_date": now.isoformat(),
            "note": "Cơm trưa căn tin",
        }
        response = auth_client.post(
            reverse("transaction-list-create"), payload, format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED
        cash.refresh_from_db()
        budget.refresh_from_db()
        assert cash.balance == Decimal("950000.00")
        assert budget.spent_amount == Decimal("430000.00")

        alerts = BudgetAlertLog.objects.filter(
            user=student_user, alert_type=BudgetAlertLog.AlertType.WARNING_80
        )
        assert alerts.exists()

        # Lọc đúng một ngày phải lấy cả giao dịch phát sinh trong ngày đó.
        list_url = reverse("transaction-list-create")
        day = local_date.isoformat()
        same_day = auth_client.get(list_url, {"start_date": day, "end_date": day, "wallet_id": ""})
        assert len(same_day.data["data"]) == 2
        for bad in ({"min_amount": "abc"}, {"end_date": "2026-02-30"}, {"wallet_id": "abc"}):
            assert auth_client.get(list_url, bad).status_code == status.HTTP_400_BAD_REQUEST

    def test_record_outlier_expense_triggers_anomaly_flag(
        self,
        auth_client,
        student_user,
        sample_wallets,
        food_category,
        historical_transactions,
    ):
        cash, _ = sample_wallets
        payload = {
            "wallet": str(cash.id),
            "category": str(food_category.id),
            "transaction_type": "EXPENSE",
            "amount": "850000.00",
            "note": "Chi tiêu đột biến",
        }
        response = auth_client.post(
            reverse("transaction-list-create"), payload, format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["data"]["is_anomaly"] is True
        assert response.data["data"]["anomaly_score"] > 2.5

    def test_soft_delete_transaction_refunds_wallet_balance(
        self, auth_client, sample_wallets, food_category
    ):
        cash, _ = sample_wallets
        create_res = auth_client.post(
            reverse("transaction-list-create"),
            {
                "wallet": str(cash.id),
                "category": str(food_category.id),
                "transaction_type": "EXPENSE",
                "amount": "100000.00",
                "note": "Mua sách",
            },
            format="json",
        )
        tx_id = create_res.data["data"]["id"]
        cash.refresh_from_db()
        assert cash.balance == Decimal("900000.00")

        del_res = auth_client.delete(
            reverse("transaction-detail", kwargs={"transaction_id": tx_id})
        )
        assert del_res.status_code == status.HTTP_200_OK
        cash.refresh_from_db()
        assert cash.balance == Decimal("1000000.00")

    def test_edit_and_delete_expense_update_all_affected_budgets(
        self, auth_client, student_user, sample_wallets, food_category
    ):
        cash, _ = sample_wallets
        study_category = ExpenseCategory.objects.create(
            name="Đồ dùng học tập", category_type=ExpenseCategory.CategoryType.EXPENSE
        )

        def create_budget(month, category=None):
            return MonthlyBudget.objects.create(
                user=student_user, month=month, year=2026, category=category,
                allocated_amount=Decimal("500000.00"),
            )

        budget_ids = [
            create_budget(1).pk,
            create_budget(1, food_category).pk,
            create_budget(2).pk,
            create_budget(2, study_category).pk,
        ]

        def assert_balances(wallet_balance, spending):
            cash.refresh_from_db()
            stored = dict(MonthlyBudget.objects.values_list("pk", "spent_amount"))
            assert cash.balance == Decimal(wallet_balance)
            assert [stored[pk] for pk in budget_ids] == [Decimal(value) for value in spending]

        response = auth_client.post(
            reverse("transaction-list-create"),
            {
                "wallet": str(cash.id),
                "category": str(food_category.id),
                "transaction_type": "EXPENSE",
                "amount": "120000.00",
                "transaction_date": "2026-01-31T16:59:00Z",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        detail_url = reverse(
            "transaction-detail", kwargs={"transaction_id": response.data["data"]["id"]}
        )
        assert_balances("880000", ["120000", "120000", "0", "0"])

        response = auth_client.put(detail_url, {"amount": "70000.00"}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert_balances("930000", ["70000", "70000", "0", "0"])

        response = auth_client.put(
            detail_url,
            {
                "category": str(study_category.id),
                "transaction_date": "2026-01-31T17:00:00Z",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        assert_balances("930000", ["0", "0", "70000", "70000"])

        assert auth_client.delete(detail_url).status_code == status.HTTP_200_OK
        assert_balances("1000000", ["0", "0", "0", "0"])

    def test_pay_recurring_bill_ktx(
        self, auth_client, student_user, sample_wallets, food_category
    ):
        cash, _ = sample_wallets
        bill = RecurringBill.objects.create(
            user=student_user,
            wallet=cash,
            category=food_category,
            title="Tiền phòng KTX Khu B",
            amount=Decimal("450000.00"),
            due_day=5,
        )
        res = auth_client.post(
            reverse("recurring-bill-pay", kwargs={"bill_id": bill.id}),
            {},
            format="json",
        )
        assert res.status_code == status.HTTP_200_OK
        assert res.data["data"]["bill"]["status"] == "PAID"
        cash.refresh_from_db()
        assert cash.balance == Decimal("550000.00")

    def test_recurring_bill_rejects_wallet_or_category_of_another_student(
        self, auth_client, student_user, sample_wallets, food_category, other_student_assets
    ):
        cash, _ = sample_wallets
        foreign_wallet, foreign_category = other_student_assets
        list_url = reverse("recurring-bill-list-create")
        base = {"title": "Tiền mạng 4G", "amount": "90000.00", "due_day": 10}

        res = auth_client.post(list_url, {**base, "wallet": str(foreign_wallet.pk)}, format="json")
        assert res.status_code == status.HTTP_400_BAD_REQUEST
        res = auth_client.post(
            list_url, {**base, "wallet": str(cash.pk), "category": str(foreign_category.pk)},
            format="json",
        )
        assert res.status_code == status.HTTP_400_BAD_REQUEST
        assert not RecurringBill.objects.filter(user=student_user).exists()

        res = auth_client.post(
            list_url, {**base, "wallet": str(cash.pk), "category": str(food_category.pk)},
            format="json",
        )
        assert res.status_code == status.HTTP_201_CREATED
        bill_id = res.data["data"]["id"]

        detail_url = reverse("recurring-bill-detail", kwargs={"bill_id": bill_id})
        res = auth_client.put(detail_url, {"wallet": str(foreign_wallet.pk)}, format="json")
        assert res.status_code == status.HTTP_400_BAD_REQUEST
        assert RecurringBill.objects.get(pk=bill_id).wallet_id == cash.pk

    @pytest.mark.parametrize(
        ("frequency", "retry_at", "next_period_at"),
        [
            ("MONTHLY", "2026-01-31T16:59:00Z", "2026-01-31T17:00:00Z"),
            ("QUARTERLY", "2026-03-31T16:59:00Z", "2026-03-31T17:00:00Z"),
            ("SEMESTER", "2026-06-30T16:59:00Z", "2026-06-30T17:00:00Z"),
        ],
    )
    def test_recurring_bill_allows_only_one_payment_per_local_period(
        self, auth_client, student_user, sample_wallets, food_category,
        monkeypatch, frequency, retry_at, next_period_at,
    ):
        cash, momo = sample_wallets
        bill = RecurringBill.objects.create(
            user=student_user, wallet=cash, category=food_category,
            title="Tiền phòng KTX", amount=Decimal("50000.00"), due_day=5,
            frequency=frequency,
        )
        budget = MonthlyBudget.objects.create(
            user=student_user, month=1, year=2026, allocated_amount=Decimal("500000.00")
        )
        pay_url = reverse("recurring-bill-pay", kwargs={"bill_id": bill.pk})
        first_paid_at = datetime(2026, 1, 5, 5, tzinfo=datetime_timezone.utc)

        monkeypatch.setattr(timezone, "now", lambda: first_paid_at)
        assert auth_client.post(pay_url, {}, format="json").status_code == status.HTTP_200_OK

        monkeypatch.setattr(timezone, "now", lambda: datetime.fromisoformat(retry_at))
        duplicate = auth_client.post(pay_url, {"wallet_id": str(momo.pk)}, format="json")
        assert duplicate.status_code == status.HTTP_400_BAD_REQUEST
        assert duplicate.data["error"]["code"] == "business_logic_error"
        cash.refresh_from_db()
        momo.refresh_from_db()
        bill.refresh_from_db()
        budget.refresh_from_db()
        assert cash.balance == Decimal("950000.00")
        assert momo.balance == Decimal("500000.00")
        assert bill.last_paid_at == first_paid_at
        assert budget.spent_amount == Decimal("50000.00")
        assert ExpenseTransaction.objects.filter(user=student_user).count() == 1

        next_paid_at = datetime.fromisoformat(next_period_at)
        monkeypatch.setattr(timezone, "now", lambda: next_paid_at)
        assert auth_client.post(pay_url, {}, format="json").status_code == status.HTTP_200_OK
        cash.refresh_from_db()
        bill.refresh_from_db()
        assert cash.balance == Decimal("900000.00")
        assert bill.last_paid_at == next_paid_at
        # Đã trả trong kỳ thì không còn chờ; cùng ngày này năm sau (kỳ mới) lại phải trả.
        pending_total = BudgetRepository().get_pending_fixed_bills_total
        this_period = timezone.localdate(next_paid_at)
        assert pending_total(user_id=student_user.id, reference_date=this_period) == 0
        assert pending_total(
            user_id=student_user.id, reference_date=this_period.replace(year=2027)
        ) == Decimal("50000.00")
        assert ExpenseTransaction.objects.filter(user=student_user).count() == 2

    def test_clone_previous_month_budget_and_mark_alert_read(
        self, auth_client, student_user, food_category
    ):
        now = timezone.now()
        prev_month = 12 if now.month == 1 else now.month - 1
        prev_year = now.year - 1 if now.month == 1 else now.year
        MonthlyBudget.objects.create(
            user=student_user,
            category=food_category,
            month=prev_month,
            year=prev_year,
            allocated_amount=Decimal("1800000.00"),
        )
        clone_res = auth_client.post(
            reverse("budget-clone-previous"),
            {"month": now.month, "year": now.year},
            format="json",
        )
        assert clone_res.status_code == status.HTTP_201_CREATED
        assert len(clone_res.data["data"]) >= 1

        alert = BudgetAlertLog.objects.create(
            user=student_user,
            alert_type=BudgetAlertLog.AlertType.WARNING_80,
            message="Cảnh báo mẫu",
        )
        read_res = auth_client.patch(
            reverse("alerts-mark-read", kwargs={"alert_id": alert.id})
        )
        assert read_res.status_code == status.HTTP_200_OK
        assert read_res.data["data"]["is_read"] is True


@pytest.mark.django_db
class TestTransactionOwnershipAndTransfers:
    def _expense_payload(self, wallet, category):
        return {
            "wallet": str(wallet.id),
            "category": str(category.id),
            "transaction_type": "EXPENSE",
            "amount": "50000.00",
        }

    def test_create_rejects_category_of_another_student(
        self, auth_client, student_user, sample_wallets, other_student_assets
    ):
        cash, _ = sample_wallets
        _, other_category = other_student_assets
        response = auth_client.post(
            reverse("transaction-list-create"),
            self._expense_payload(cash, other_category),
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert other_category.name not in str(response.data)
        cash.refresh_from_db()
        assert cash.balance == Decimal("1000000.00")
        assert not ExpenseTransaction.objects.filter(user=student_user).exists()

    def test_update_rejects_category_of_another_student(
        self, auth_client, sample_wallets, food_category, other_student_assets
    ):
        cash, _ = sample_wallets
        _, other_category = other_student_assets
        created = auth_client.post(
            reverse("transaction-list-create"),
            self._expense_payload(cash, food_category),
            format="json",
        )
        tx_id = created.data["data"]["id"]
        response = auth_client.put(
            reverse("transaction-detail", kwargs={"transaction_id": tx_id}),
            {"category": str(other_category.id)},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert ExpenseTransaction.objects.get(id=tx_id).category_id == food_category.id

    def test_create_and_update_accept_own_private_category(
        self, auth_client, student_user, sample_wallets, food_category
    ):
        cash, _ = sample_wallets
        own_category = ExpenseCategory.objects.create(
            user=student_user, name="Câu lạc bộ",
            category_type=ExpenseCategory.CategoryType.EXPENSE,
        )
        created = auth_client.post(
            reverse("transaction-list-create"),
            self._expense_payload(cash, own_category),
            format="json",
        )
        assert created.status_code == status.HTTP_201_CREATED
        updated = auth_client.put(
            reverse("transaction-detail", kwargs={"transaction_id": created.data["data"]["id"]}),
            {"category": str(food_category.id)},
            format="json",
        )
        assert updated.status_code == status.HTTP_200_OK
        assert updated.data["data"]["category_name"] == food_category.name

    def _transfer(self, auth_client, cash, momo):
        response = auth_client.post(
            reverse("wallet-transfer"),
            {
                "source_wallet_id": str(cash.id),
                "target_wallet_id": str(momo.id),
                "amount": "250000.00",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        return ExpenseTransaction.objects.get(
            transaction_type=ExpenseTransaction.TransactionType.TRANSFER
        )

    def _assert_balances(self, cash, momo, cash_balance, momo_balance):
        cash.refresh_from_db()
        momo.refresh_from_db()
        assert (cash.balance, momo.balance) == (Decimal(cash_balance), Decimal(momo_balance))

    def test_transaction_api_rejects_new_transfer(self, auth_client, sample_wallets):
        cash, momo = sample_wallets
        response = auth_client.post(
            reverse("transaction-list-create"),
            {"wallet": str(cash.id), "transaction_type": "TRANSFER", "amount": "50000.00"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["error"]["code"] == "business_logic_error"
        assert not ExpenseTransaction.objects.exists()
        self._assert_balances(cash, momo, "1000000.00", "500000.00")

    def test_transfer_amount_cannot_be_edited(self, auth_client, sample_wallets):
        cash, momo = sample_wallets
        transfer = self._transfer(auth_client, cash, momo)
        response = auth_client.put(
            reverse("transaction-detail", kwargs={"transaction_id": transfer.id}),
            {"amount": "100000.00"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["error"]["code"] == "business_logic_error"
        transfer.refresh_from_db()
        assert transfer.amount == Decimal("250000.00")
        self._assert_balances(cash, momo, "750000.00", "750000.00")

    def test_transfer_note_can_be_edited(self, auth_client, sample_wallets):
        cash, momo = sample_wallets
        transfer = self._transfer(auth_client, cash, momo)
        response = auth_client.put(
            reverse("transaction-detail", kwargs={"transaction_id": transfer.id}),
            {"amount": "250000.00", "note": "Nạp MoMo trả tiền trọ"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        transfer.refresh_from_db()
        assert transfer.note == "Nạp MoMo trả tiền trọ"
        self._assert_balances(cash, momo, "750000.00", "750000.00")

    def test_transfer_cannot_be_deleted(self, auth_client, sample_wallets):
        cash, momo = sample_wallets
        transfer = self._transfer(auth_client, cash, momo)
        response = auth_client.delete(
            reverse("transaction-detail", kwargs={"transaction_id": transfer.id})
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["error"]["code"] == "business_logic_error"
        assert ExpenseTransaction.objects.filter(id=transfer.id, is_deleted=False).exists()
        self._assert_balances(cash, momo, "750000.00", "750000.00")
