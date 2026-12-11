from django.db import migrations, models


def archive_duplicate_overall_budgets(apps, schema_editor):
    MonthlyBudget = apps.get_model("finance", "MonthlyBudget")
    overall_budgets = MonthlyBudget.objects.using(schema_editor.connection.alias).filter(
        is_deleted=False, category__isnull=True
    )
    duplicates = (
        overall_budgets.order_by()
        .values("user_id", "month", "year")
        .annotate(count=models.Count("pk"))
        .filter(count__gt=1)
    )
    for group in duplicates.iterator():
        matching = overall_budgets.filter(
            user_id=group["user_id"], month=group["month"], year=group["year"]
        )
        keep = matching.order_by("-updated_at", "-created_at", "pk").first()
        matching.exclude(pk=keep.pk).update(is_deleted=True)


class Migration(migrations.Migration):
    dependencies = [("finance", "0002_budgetalertlog_predicted_exhaustion_date_and_more")]

    operations = [
        migrations.RunPython(archive_duplicate_overall_budgets, migrations.RunPython.noop),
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
