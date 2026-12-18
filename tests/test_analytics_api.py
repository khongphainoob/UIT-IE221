"""W4.06: three reports for the same student ledger at the end of June."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.finance.engines import burn_rate_engine
from apps.finance.models import ExpenseTransaction, UserAccount, Wallet


@pytest.fixture
def june_ledger(student_user, sample_wallets, food_category, monkeypatch):
    class JuneClose(date):
        @classmethod
        def today(cls):
            return cls(2026, 6, 30)

    monkeypatch.setattr(burn_rate_engine, "date", JuneClose)
    student_user.monthly_income_limit = Decimal("2000000")
    student_user.save(update_fields=["monthly_income_limit"])
    cash, _ = sample_wallets
    first_day = datetime(2026, 6, 15, 5, tzinfo=timezone.utc)
    records = [
        ExpenseTransaction(
            user=student_user, wallet=cash, category=food_category,
            amount=amount, transaction_date=first_day + timedelta(days=day),
        )
        for day, amount in enumerate([Decimal("40000")] * 15 + [Decimal("950000")])
    ]
    ExpenseTransaction.objects.bulk_create(records)
    # A separate student's money must not change any of the three reports.
    other = UserAccount.objects.create_user(email="22527779@gm.uit.edu.vn", student_code="22527779")
    other_wallet = Wallet.objects.create(user=other, name="Other wallet", balance=5000000)
    ExpenseTransaction.objects.create(
        user=other, wallet=other_wallet, category=food_category, amount=5000000,
        transaction_date=first_day,
    )
    return records[-1]


def test_forecast_uses_own_balance_and_last_seven_days(auth_client, june_ledger):
    response = auth_client.get(reverse("analytics-burn-rate-forecast"))
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["current_balance"] == 1500000
    assert data["average_daily_burn"] == 96875
    assert data["rolling_7d_burn_rate"] == 170000
    assert data["remaining_days_in_month"] == 1
    assert data["safe_daily_allowance"] == 1500000
    assert data["daily_burn_rate"] > 0
    days = data["days_until_exhaustion"]
    assert days >= 0
    assert data["predicted_exhaustion_date"] == (date(2026, 6, 30) + timedelta(days=days)).isoformat()


def test_anomaly_report_identifies_only_the_students_unusual_expense(auth_client, june_ledger):
    response = auth_client.get(reverse("analytics-detect-anomalies"))
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total_analyzed"] == 16
    assert data["anomaly_count"] == 1
    assert [(item["id"], item["amount"]) for item in data["anomalies"]] == [
        (str(june_ledger.pk), 950000),
    ]


def test_health_score_for_essential_spending_at_month_end(auth_client, june_ledger):
    response = auth_client.get(reverse("analytics-financial-health"))
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["spending_structure"]["essential_spent"] == 1550000
    assert data["spending_structure"]["non_essential_spent"] == 0
    # Only budget usage contributes a penalty: 1,550,000 / 2,000,000 * 35.
    assert data["financial_health_score"] == 73
    probabilities = data["risk_probabilities"]
    assert sum(probabilities.values()) == pytest.approx(1, abs=0.0002)
    assert probabilities[data["risk_level"]] == max(probabilities.values())
