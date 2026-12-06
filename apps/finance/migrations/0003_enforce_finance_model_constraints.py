from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("finance", "0002_budgetalertlog_predicted_exhaustion_date_and_more"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="expensetransaction",
            constraint=models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="check_transaction_amount_positive",
            ),
        ),
        migrations.AddConstraint(
            model_name="monthlybudget",
            constraint=models.CheckConstraint(
                condition=models.Q(month__range=(1, 12)),
                name="check_budget_month_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="monthlybudget",
            constraint=models.CheckConstraint(
                condition=models.Q(year__range=(2020, 2100)),
                name="check_budget_year_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="monthlybudget",
            constraint=models.CheckConstraint(
                condition=models.Q(allocated_amount__gt=0),
                name="check_budget_allocation_positive",
            ),
        ),
        migrations.AddConstraint(
            model_name="monthlybudget",
            constraint=models.CheckConstraint(
                condition=models.Q(spent_amount__gte=0),
                name="check_budget_spent_non_negative",
            ),
        ),
        migrations.AddConstraint(
            model_name="monthlybudget",
            constraint=models.CheckConstraint(
                condition=models.Q(alert_threshold_pct__range=(10, 100)),
                name="check_budget_alert_threshold_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="recurringbill",
            constraint=models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="check_bill_amount_positive",
            ),
        ),
        migrations.AddConstraint(
            model_name="recurringbill",
            constraint=models.CheckConstraint(
                condition=models.Q(due_day__range=(1, 31)),
                name="check_bill_due_day_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="useraccount",
            constraint=models.CheckConstraint(
                condition=models.Q(monthly_income_limit__gte=0),
                name="check_user_monthly_income_non_negative",
            ),
        ),
    ]
