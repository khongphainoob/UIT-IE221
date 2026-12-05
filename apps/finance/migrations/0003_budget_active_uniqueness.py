from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("finance", "0002_budgetalertlog_predicted_exhaustion_date_and_more")]

    operations = [
        migrations.AlterUniqueTogether(name="monthlybudget", unique_together=set()),
        migrations.AddConstraint(
            model_name="monthlybudget",
            constraint=models.UniqueConstraint(
                fields=("user", "category", "month", "year"),
                condition=models.Q(is_deleted=False, category__isnull=False),
                name="unique_active_category_budget",
            ),
        ),
        migrations.AddConstraint(
            model_name="monthlybudget",
            constraint=models.UniqueConstraint(
                fields=("user", "month", "year"),
                condition=models.Q(is_deleted=False, category__isnull=True),
                name="unique_active_overall_budget",
            ),
        ),
    ]
