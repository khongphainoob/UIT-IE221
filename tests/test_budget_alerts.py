from datetime import datetime
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.finance.models import BudgetAlertLog, ExpenseTransaction, MonthlyBudget, UserAccount


@pytest.mark.django_db
class TestBudgetAlerts:
    def test_threshold_boundaries_and_no_continuous_duplicates(
        self, auth_client, student_user, sample_wallets, food_category
    ):
        wallet, _ = sample_wallets
        budget = MonthlyBudget.objects.create(
            user=student_user, category=food_category,
            month=6, year=2026, allocated_amount=Decimal("100.00"),
        )
        for amount, expected in [
            ("79.00", []),
            ("1.00", [BudgetAlertLog.AlertType.WARNING_80]),
            ("19.00", [BudgetAlertLog.AlertType.WARNING_80]),
            ("1.00", [BudgetAlertLog.AlertType.WARNING_80, BudgetAlertLog.AlertType.CRITICAL]),
            ("1.00", [BudgetAlertLog.AlertType.WARNING_80, BudgetAlertLog.AlertType.CRITICAL]),
        ]:
            response = auth_client.post(reverse("transaction-list-create"), {
                "wallet": str(wallet.id), "category": str(food_category.id),
                "transaction_type": "EXPENSE", "amount": amount,
                "transaction_date": "2026-06-15T12:00:00+07:00",
            }, format="json")
            assert response.status_code == 201
            types = list(BudgetAlertLog.objects.filter(
                budget=budget, alert_type__in=[
                    BudgetAlertLog.AlertType.WARNING_80,
                    BudgetAlertLog.AlertType.CRITICAL,
                ]
            ).order_by("created_at").values_list("alert_type", flat=True))
            assert types == expected
        budget.refresh_from_db()
        assert budget.spent_amount == Decimal("101.00")
        assert all(alert.user_id == student_user.id for alert in BudgetAlertLog.objects.filter(budget=budget))

    def test_one_expense_can_cross_both_thresholds(self, auth_client, student_user, sample_wallets, food_category):
        wallet, _ = sample_wallets
        budget = MonthlyBudget.objects.create(
            user=student_user, category=food_category,
            month=6, year=2026, allocated_amount=Decimal("100.00"),
        )
        response = auth_client.post(reverse("transaction-list-create"), {
            "wallet": str(wallet.id), "category": str(food_category.id),
            "transaction_type": "EXPENSE", "amount": "120.00",
            "transaction_date": "2026-06-15T12:00:00+07:00",
        }, format="json")
        assert response.status_code == 201
        tx_id = response.data["data"]["id"]
        alerts = BudgetAlertLog.objects.filter(budget=budget, transaction_id=tx_id)
        assert set(alerts.values_list("alert_type", flat=True)) == {
            BudgetAlertLog.AlertType.WARNING_80, BudgetAlertLog.AlertType.CRITICAL,
        }

    def test_reconfiguration_only_alerts_on_new_crossing(
        self, auth_client, student_user, food_category, sample_wallets
    ):
        wallet, _ = sample_wallets
        budget = MonthlyBudget.objects.create(
            user=student_user, category=food_category, month=6, year=2026,
            allocated_amount=Decimal("100.00"), spent_amount=Decimal("79.00"),
        )
        ExpenseTransaction.objects.create(
            user=student_user, wallet=wallet, category=food_category,
            amount=Decimal("79.00"),
            transaction_date=timezone.make_aware(datetime(2026, 6, 15)),
        )
        detail = reverse("budget-detail", kwargs={"budget_id": budget.id})
        assert auth_client.put(detail, {"allocated_amount": "90.00"}, format="json").status_code == 200
        assert auth_client.put(detail, {"allocated_amount": "90.00"}, format="json").status_code == 200
        assert BudgetAlertLog.objects.filter(budget=budget, alert_type="WARNING_80").count() == 1

    def test_list_and_mark_read_only_own_alerts(self, auth_client, student_user, food_category):
        other = UserAccount.objects.create_user(
            email="22520002@gm.uit.edu.vn", password="Password@123",
            student_code="22520002", full_name="Other",
        )
        own_budget = MonthlyBudget.objects.create(
            user=student_user, category=food_category, month=6, year=2026,
            allocated_amount=Decimal("100.00"),
        )
        own = BudgetAlertLog.objects.create(
            user=student_user, budget=own_budget, alert_type="WARNING_80", message="Own",
        )
        foreign = BudgetAlertLog.objects.create(
            user=other, alert_type="CRITICAL", message="Foreign",
        )
        listed = auth_client.get(reverse("alerts-list"))
        assert listed.status_code == 200
        assert [item["id"] for item in listed.data["data"]] == [str(own.id)]
        assert str(listed.data["data"][0]["budget"]) == str(own_budget.id)
        assert auth_client.patch(reverse("alerts-mark-read", kwargs={"alert_id": foreign.id})).status_code == 404
        read = auth_client.patch(reverse("alerts-mark-read", kwargs={"alert_id": own.id}))
        assert read.status_code == 200
        own.refresh_from_db()
        foreign.refresh_from_db()
        assert own.is_read is True
        assert foreign.is_read is False
        assert auth_client.patch(reverse("alerts-mark-read", kwargs={"alert_id": own.id})).status_code == 200
        assert BudgetAlertLog.objects.filter(user=student_user).count() == 1

    def test_warning_rearms_after_usage_drops_below_threshold(
        self, auth_client, student_user, sample_wallets, food_category
    ):
        wallet, _ = sample_wallets
        budget = MonthlyBudget.objects.create(
            user=student_user, category=food_category,
            month=6, year=2026, allocated_amount=Decimal("100.00"),
        )
        created = auth_client.post(reverse("transaction-list-create"), {
            "wallet": str(wallet.id), "category": str(food_category.id),
            "transaction_type": "EXPENSE", "amount": "80.00",
            "transaction_date": "2026-06-15T12:00:00+07:00",
        }, format="json")
        assert created.status_code == 201
        detail = reverse("transaction-detail", kwargs={"transaction_id": created.data["data"]["id"]})
        assert auth_client.put(detail, {"amount": "79.00"}, format="json").status_code == 200
        assert auth_client.put(detail, {"amount": "80.00"}, format="json").status_code == 200
        assert BudgetAlertLog.objects.filter(budget=budget, alert_type="WARNING_80").count() == 2

    def test_threshold_configured_at_100_logs_only_critical(
        self, auth_client, student_user, sample_wallets, food_category
    ):
        wallet, _ = sample_wallets
        budget = MonthlyBudget.objects.create(
            user=student_user, category=food_category,
            month=6, year=2026, allocated_amount=Decimal("100.00"),
            alert_threshold_pct=100,
        )
        response = auth_client.post(reverse("transaction-list-create"), {
            "wallet": str(wallet.id), "category": str(food_category.id),
            "transaction_type": "EXPENSE", "amount": "100.00",
            "transaction_date": "2026-06-15T12:00:00+07:00",
        }, format="json")
        assert response.status_code == 201
        assert list(BudgetAlertLog.objects.filter(budget=budget).values_list("alert_type", flat=True)) == [
            BudgetAlertLog.AlertType.CRITICAL
        ]

    def test_lowering_threshold_below_current_usage_creates_one_warning(
        self, auth_client, student_user, sample_wallets, food_category
    ):
        wallet, _ = sample_wallets
        budget = MonthlyBudget.objects.create(
            user=student_user, category=food_category,
            month=6, year=2026, allocated_amount=Decimal("100.00"),
            spent_amount=Decimal("85.00"), alert_threshold_pct=90,
        )
        ExpenseTransaction.objects.create(
            user=student_user, wallet=wallet, category=food_category,
            amount=Decimal("85.00"),
            transaction_date=timezone.make_aware(datetime(2026, 6, 15)),
        )
        detail = reverse("budget-detail", kwargs={"budget_id": budget.id})
        assert auth_client.put(detail, {"alert_threshold_pct": 80}, format="json").status_code == 200
        assert BudgetAlertLog.objects.filter(budget=budget, alert_type="WARNING_80").count() == 1
        assert auth_client.put(detail, {"alert_threshold_pct": 80}, format="json").status_code == 200
        assert BudgetAlertLog.objects.filter(budget=budget, alert_type="WARNING_80").count() == 1
