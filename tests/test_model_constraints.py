"""Verify that database writes enforce finance model constraints."""
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from apps.finance.models import ExpenseTransaction, MonthlyBudget, RecurringBill


@pytest.fixture
def finance_records(student_user, sample_wallets):
    wallet, _ = sample_wallets
    return {
        "user": student_user,
        "budget": MonthlyBudget.objects.create(
            user=student_user,
            month=1,
            year=2026,
            allocated_amount=Decimal("100000.00"),
        ),
        "transaction": ExpenseTransaction.objects.create(
            user=student_user,
            wallet=wallet,
            transaction_type=ExpenseTransaction.TransactionType.TRANSFER,
            amount=Decimal("1000.00"),
        ),
        "bill": RecurringBill.objects.create(
            user=student_user,
            title="Tiền phòng KTX",
            amount=Decimal("1000.00"),
            due_day=15,
        ),
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("record_name", "field", "valid_value", "invalid_value"),
    [
        ("user", "monthly_income_limit", Decimal("0.00"), Decimal("-0.01")),
        ("budget", "month", 1, 0),
        ("budget", "month", 12, 13),
        ("budget", "year", 2020, 2019),
        ("budget", "year", 2100, 2101),
        ("budget", "allocated_amount", Decimal("0.01"), Decimal("0.00")),
        ("budget", "spent_amount", Decimal("0.00"), Decimal("-0.01")),
        ("budget", "alert_threshold_pct", 10, 9),
        ("budget", "alert_threshold_pct", 100, 101),
        ("transaction", "amount", Decimal("0.01"), Decimal("0.00")),
        ("bill", "amount", Decimal("0.01"), Decimal("0.00")),
        ("bill", "due_day", 1, 0),
        ("bill", "due_day", 31, 32),
    ],
)
def test_finance_database_constraints(
    finance_records, record_name, field, valid_value, invalid_value
):
    record = finance_records[record_name]
    rows = type(record).objects.filter(pk=record.pk)
    assert rows.update(**{field: valid_value}) == 1

    with pytest.raises(IntegrityError), transaction.atomic():
        rows.update(**{field: invalid_value})

    record.refresh_from_db()
    assert getattr(record, field) == valid_value
