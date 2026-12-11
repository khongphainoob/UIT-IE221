from decimal import Decimal

from django.db import migrations
from django.db.models import Sum


def recalculate_spent_amounts(apps, schema_editor):
    MonthlyBudget = apps.get_model("finance", "MonthlyBudget")
    ExpenseTransaction = apps.get_model("finance", "ExpenseTransaction")
    alias = schema_editor.connection.alias
    budgets = MonthlyBudget.objects.using(alias).filter(is_deleted=False)
    expenses = ExpenseTransaction.objects.using(alias).filter(
        is_deleted=False, transaction_type="EXPENSE"
    )

    for budget in budgets.iterator():
        matching = expenses.filter(
            user_id=budget.user_id,
            transaction_date__year=budget.year,
            transaction_date__month=budget.month,
        )
        if budget.category_id is not None:
            matching = matching.filter(category_id=budget.category_id)
        spent_amount = matching.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        if spent_amount != budget.spent_amount:
            budgets.filter(pk=budget.pk).update(spent_amount=spent_amount)


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0003_budget_active_uniqueness"),
        ("finance", "0003_enforce_finance_model_constraints"),
    ]

    operations = [
        migrations.RunPython(recalculate_spent_amounts, migrations.RunPython.noop),
    ]
