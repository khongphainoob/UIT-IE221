from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

import pytest
from unittest.mock import patch
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from apps.finance.models import ExpenseCategory, ExpenseTransaction, MonthlyBudget, UserAccount


@pytest.mark.django_db
class TestMonthlyBudgets:
    def test_null_category_and_filtered_list(self, auth_client, food_category):
        url = reverse("budget-list-create")
        payload = {"month": 6, "year": 2026, "allocated_amount": "500000.00"}
        overall = auth_client.post(url, {**payload, "category": None}, format="json")
        assert overall.status_code == 201
        category = str(food_category.pk)
        specific = auth_client.post(url, {**payload, "category": category}, format="json")
        assert specific.status_code == 201
        listing = auth_client.get(url, {"month": 6, "year": 2026, "category": category})
        assert listing.json()["data"] == [specific.json()["data"]]

    def test_update_requires_json_object(self, auth_client, student_user):
        budget = MonthlyBudget.objects.create(
            user=student_user, month=6, year=2026, allocated_amount=500000
        )
        url = reverse("budget-detail", kwargs={"budget_id": budget.pk})
        response = auth_client.put(url, [{"allocated_amount": 123}], format="json")
        assert response.status_code == 400
        assert response.json()["error_code"] == "validation_error"
        budget.refresh_from_db()
        assert budget.allocated_amount == 500000

    def test_invalid_budget_returns_field_errors_and_writes_nothing(self, auth_client, student_user):
        response = auth_client.post(reverse("budget-list-create"), {
            "month": 13, "year": 2026, "allocated_amount": "-1.00",
        }, format="json")
        assert response.status_code == 400
        body = response.json()
        assert body["success"] is False
        assert body["status"] == "error"
        assert body["error_code"] == body["error"]["code"] == "validation_error"
        assert body["message"] == body["error"]["message"]
        assert {"month", "allocated_amount"} <= body["error"]["details"].keys()
        assert not MonthlyBudget.objects.filter(user=student_user).exists()

    def test_clone_preserves_existing_target_configuration(self, auth_client, student_user, food_category):
        for category in (None, food_category):
            MonthlyBudget.objects.create(user=student_user, category=category, month=11,
                                         year=2026, allocated_amount=Decimal("800000"))
        target = MonthlyBudget.objects.create(user=student_user, month=12, year=2026,
                                              allocated_amount=Decimal("350000"), alert_threshold_pct=95)
        response = auth_client.post(reverse("budget-clone-previous"), {"month": 12, "year": 2026}, format="json")
        assert response.status_code == 400
        assert response.json()["error_code"] == "business_logic_error"
        remaining = MonthlyBudget.objects.get(user=student_user, month=12, year=2026)
        assert (remaining.id, remaining.allocated_amount, remaining.alert_threshold_pct) == (
            target.id, Decimal("350000"), 95,
        )

    def test_create_rejects_duplicate_and_client_spent(self, auth_client, student_user, food_category):
        payload = {"category": str(food_category.id), "month": 6, "year": 2026,
                   "allocated_amount": "500000.00", "spent_amount": "999999.00"}
        first = auth_client.post(reverse("budget-list-create"), payload, format="json")
        assert first.status_code == 201
        assert Decimal(first.data["data"]["spent_amount"]) == Decimal("0.00")
        duplicate = auth_client.post(reverse("budget-list-create"), payload, format="json")
        assert duplicate.status_code == 400
        assert MonthlyBudget.objects.filter(user=student_user, category=food_category, month=6, year=2026).count() == 1

    def test_overall_budget_also_rejects_duplicate(self, auth_client, student_user):
        payload = {"month": 6, "year": 2026, "allocated_amount": "500000.00"}
        assert auth_client.post(reverse("budget-list-create"), payload, format="json").status_code == 201
        assert auth_client.post(reverse("budget-list-create"), payload, format="json").status_code == 400

    def test_spent_is_derived_from_active_expenses_after_edit_and_delete(
        self, auth_client, student_user, food_category, sample_wallets
    ):
        wallet, _ = sample_wallets
        budget = MonthlyBudget.objects.create(user=student_user, category=food_category, month=6,
                                              year=2026, allocated_amount=Decimal("500000.00"))
        tx = ExpenseTransaction.objects.create(user=student_user, wallet=wallet, category=food_category,
                                               amount=Decimal("120000.00"),
                                               transaction_date=timezone.make_aware(datetime(2026, 6, 3)))
        ExpenseTransaction.objects.create(user=student_user, wallet=wallet, category=food_category,
                                          transaction_type="INCOME", amount=Decimal("50000.00"),
                                          transaction_date=timezone.make_aware(datetime(2026, 6, 4)))
        url = reverse("budget-list-create") + "?month=6&year=2026"
        assert Decimal(auth_client.get(url).data["data"][0]["spent_amount"]) == Decimal("120000.00")
        tx.amount = Decimal("70000.00")
        tx.save()
        assert Decimal(auth_client.get(url).data["data"][0]["spent_amount"]) == Decimal("70000.00")
        tx.soft_delete()
        assert Decimal(auth_client.get(url).data["data"][0]["spent_amount"]) == Decimal("0.00")

    def test_clone_preserves_config_but_uses_target_month_transactions(
        self, auth_client, student_user, food_category, sample_wallets
    ):
        wallet, _ = sample_wallets
        MonthlyBudget.objects.create(user=student_user, category=food_category, month=12, year=2025,
                                     allocated_amount=Decimal("300000.00"), spent_amount=Decimal("220000.00"),
                                     alert_threshold_pct=90)
        ExpenseTransaction.objects.create(user=student_user, wallet=wallet, category=food_category,
                                          amount=Decimal("25000.00"),
                                          transaction_date=timezone.make_aware(datetime(2026, 1, 2)))
        url = reverse("budget-clone-previous")
        response = auth_client.post(url, {"month": 1, "year": 2026}, format="json")
        assert response.status_code == 201
        cloned = MonthlyBudget.objects.get(user=student_user, category=food_category, month=1, year=2026)
        assert cloned.allocated_amount == Decimal("300000.00")
        assert cloned.alert_threshold_pct == 90
        assert cloned.spent_amount == Decimal("25000.00")
        assert auth_client.post(url, {"month": 1, "year": 2026}, format="json").status_code == 400
        assert MonthlyBudget.objects.filter(user=student_user, month=1, year=2026).count() == 1

    def test_owner_category_and_budget_are_isolated(self, auth_client, student_user, food_category):
        other = UserAccount.objects.create_user(email="22520001@gm.uit.edu.vn", password="Password@123",
                                                student_code="22520001", full_name="Other")
        private_category = ExpenseCategory.objects.create(user=other, name="Private")
        bad = auth_client.post(reverse("budget-list-create"),
                               {"category": str(private_category.id), "month": 6, "year": 2026,
                                "allocated_amount": "100.00"}, format="json")
        assert bad.status_code == 400
        budget = MonthlyBudget.objects.create(user=other, category=private_category, month=6,
                                              year=2026, allocated_amount=Decimal("100.00"))
        detail = reverse("budget-detail", kwargs={"budget_id": budget.id})
        assert auth_client.put(detail, {"allocated_amount": "200.00"}, format="json").status_code == 404
        assert auth_client.delete(detail).status_code == 404
        assert auth_client.get(reverse("budget-list-create")).data["data"] == []

    def test_invalid_period_and_identity_edit_are_rejected(self, auth_client, student_user, food_category):
        url = reverse("budget-list-create")
        assert auth_client.get(url + "?month=nope").status_code == 400
        assert auth_client.post(url, {"month": 13, "year": 2026,
                                      "allocated_amount": "100.00"}, format="json").status_code == 400
        budget = MonthlyBudget.objects.create(user=student_user, category=food_category, month=6,
                                              year=2026, allocated_amount=Decimal("100.00"))
        detail = reverse("budget-detail", kwargs={"budget_id": budget.id})
        assert auth_client.put(detail, {"month": 7}, format="json").status_code == 400
        assert auth_client.post(reverse("budget-clone-previous"),
                                {"month": 0, "year": 2026}, format="json").status_code == 400

    def test_edit_and_delete_expense_resync_stored_budget(
        self, auth_client, student_user, food_category, sample_wallets
    ):
        wallet, _ = sample_wallets
        now = timezone.now()
        budget = MonthlyBudget.objects.create(user=student_user, category=food_category,
                                              month=now.month, year=now.year,
                                              allocated_amount=Decimal("500000.00"))
        created = auth_client.post(reverse("transaction-list-create"), {
            "wallet": str(wallet.id), "category": str(food_category.id),
            "transaction_type": "EXPENSE", "amount": "120000.00",
        }, format="json")
        assert created.status_code == 201
        detail = reverse("transaction-detail", kwargs={"transaction_id": created.data["data"]["id"]})
        edited = auth_client.put(detail, {"amount": "70000.00"}, format="json")
        assert edited.status_code == 200
        budget.refresh_from_db()
        assert budget.spent_amount == Decimal("70000.00")
        assert auth_client.delete(detail).status_code == 200
        budget.refresh_from_db()
        assert budget.spent_amount == Decimal("0.00")

    def test_database_prevents_duplicate_overall_budget(self, student_user):
        data = {"user": student_user, "month": 6, "year": 2026,
                "allocated_amount": Decimal("100.00")}
        MonthlyBudget.objects.create(**data)
        with pytest.raises(IntegrityError), transaction.atomic():
            MonthlyBudget.objects.create(**data)

    def test_soft_deleted_budget_can_be_recreated(self, auth_client, student_user, food_category):
        old = MonthlyBudget.objects.create(user=student_user, category=food_category,
                                           month=6, year=2026,
                                           allocated_amount=Decimal("100.00"))
        old.soft_delete()
        response = auth_client.post(reverse("budget-list-create"), {
            "category": str(food_category.id), "month": 6, "year": 2026,
            "allocated_amount": "200.00",
        }, format="json")
        assert response.status_code == 201
        assert MonthlyBudget.objects.get(user=student_user, month=6, year=2026).id != old.id

    def test_utc_month_boundary_uses_local_budget_month(
        self, auth_client, student_user, food_category, sample_wallets
    ):
        wallet, _ = sample_wallets
        budget = MonthlyBudget.objects.create(user=student_user, category=food_category,
                                              month=1, year=2027,
                                              allocated_amount=Decimal("500000.00"))
        created = auth_client.post(reverse("transaction-list-create"), {
            "wallet": str(wallet.id), "category": str(food_category.id),
            "transaction_type": "EXPENSE", "amount": "100000.00",
            "transaction_date": "2026-12-31T18:00:00Z",
        }, format="json")
        assert created.status_code == 201
        budget.refresh_from_db()
        assert budget.spent_amount == Decimal("100000.00")
        detail = reverse("transaction-detail", kwargs={"transaction_id": created.data["data"]["id"]})
        assert auth_client.put(detail, {"amount": "70000.00"}, format="json").status_code == 200
        budget.refresh_from_db()
        assert budget.spent_amount == Decimal("70000.00")
        assert auth_client.delete(detail).status_code == 200
        budget.refresh_from_db()
        assert budget.spent_amount == Decimal("0.00")

    def test_default_clone_month_uses_local_date(self, auth_client, student_user, food_category):
        MonthlyBudget.objects.create(user=student_user, category=food_category,
                                     month=12, year=2026,
                                     allocated_amount=Decimal("100000.00"))
        at_local_new_year = datetime(2026, 12, 31, 18, 0, tzinfo=dt_timezone.utc)
        with patch("apps.finance.services.budget_service.timezone.now", return_value=at_local_new_year):
            result = auth_client.post(reverse("budget-clone-previous"), {}, format="json")
        assert result.status_code == 201
        assert MonthlyBudget.objects.filter(user=student_user, month=1, year=2027).exists()
