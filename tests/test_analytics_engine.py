"""
Tests for Module 5 (analytics_engine):
BurnRateForecaster, SpendingAnomalyDetector (Batch + Idempotent Scan),
MLModelRegistry (pure-Python path), FinancialHealthScorer + SavingStrategy,
and Report Export (CSV / Excel Strategy Pattern).
"""
from decimal import Decimal
import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from apps.finance.engines import (
    MLModelRegistry,
    SpendingAnomalyDetector,
)
from apps.finance.engines.contracts import VN_TZ
from apps.finance.models import BudgetAlertLog, ExpenseTransaction
from apps.finance.services import AnalyticsService


@pytest.mark.django_db
class TestAnalyticsEngines:
    def test_burn_rate_analyzer_predictions(self, auth_client, historical_transactions):
        response = auth_client.get(reverse("analytics-burn-rate-forecast"))
        assert response.status_code == status.HTTP_200_OK
        data = response.data["data"]
        assert data["status"] == "OK"
        assert data["meta"]["engine"] == "burn_rate_forecaster"
        assert data["meta"]["version"] == "2.0.0"
        assert data["meta"]["method"] in ("huber_daily_trend", "mean_baseline")
        assert data["current_balance"] == 1500000
        assert data["available_balance"] == 1500000
        assert data["daily_burn_rate"] > 0
        assert data["method_comparison"]["ewm_baseline"] > 0
        assert data["recommended_daily_limit"] > 0
        assert data["predicted_exhaustion_date"] is not None
        assert len(data["daily_trend"]) > 0

    def test_anomaly_detection_engine_identifies_outliers(self):
        now = timezone.now()
        raw_data = [
            {
                "id": str(i),
                "amount": Decimal("40000.00") + Decimal(str((i % 3) * 1000)),
                "transaction_date": now - timezone.timedelta(days=i % 10),
                "category_id": "cat-food",
                "category__name": "Ăn uống",
            }
            for i in range(15)
        ]
        raw_data.append(
            {
                "id": "999",
                "amount": Decimal("950000.00"),
                "transaction_date": now,
                "category_id": "cat-food",
                "category__name": "Ăn uống",
            }
        )

        engine = SpendingAnomalyDetector(reference_date=timezone.localdate(), tz=VN_TZ)
        result = engine.analyze(raw_data)

        assert result.total_analyzed == 16
        assert result.anomaly_count == 1
        assert result.anomalies[0].id == "999"
        assert result.anomalies[0].robust_z is not None and result.anomalies[0].robust_z > 3.5

    def test_scan_idempotent(
        self, auth_client, student_user, sample_wallets, food_category, historical_transactions
    ):
        """CS12 / G11: Quét anomaly 2 lần liên tiếp -> lần 2 không sinh thêm BudgetAlertLog trùng."""
        cash, _ = sample_wallets
        outlier = ExpenseTransaction.objects.create(
            user=student_user,
            wallet=cash,
            category=food_category,
            transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
            amount=Decimal("950000.00"),
            transaction_date=timezone.now(),
            note="Mua bàn phím đột xuất",
        )

        res1 = auth_client.post(reverse("analytics-detect-anomalies"))
        assert res1.status_code == status.HTTP_200_OK
        assert res1.data["data"]["anomaly_count"] == 1
        assert res1.data["data"]["newly_flagged"] == [str(outlier.id)]

        alerts_after_1 = BudgetAlertLog.objects.filter(
            user=student_user,
            alert_type=BudgetAlertLog.AlertType.ANOMALY,
            transaction_id=outlier.id,
        )
        assert alerts_after_1.count() == 1
        assert f"v{SpendingAnomalyDetector.version}" in alerts_after_1.first().message

        # Quét lần thứ 2 -> idempotent, không tạo alert mới, newly_flagged rỗng.
        res2 = auth_client.post(reverse("analytics-detect-anomalies"))
        assert res2.status_code == status.HTTP_200_OK
        assert res2.data["data"]["newly_flagged"] == []
        assert (
            BudgetAlertLog.objects.filter(
                user=student_user, alert_type=BudgetAlertLog.AlertType.ANOMALY
            ).count()
            == 1
        )

        # Kiểm chứng gọi qua canonical route POST /api/v1/analytics/anomalies/scan/ cũng idempotent.
        res3 = auth_client.post(reverse("analytics-anomalies-scan"))
        assert res3.status_code == status.HTTP_200_OK
        assert res3.data["data"]["newly_flagged"] == []

        # Kiểm chứng gọi trực tiếp AnalyticsService().scan_anomalies cũng idempotent tương tự.
        _, extra_ids = AnalyticsService().scan_anomalies(user_id=student_user.id)
        assert extra_ids == []

    def test_ml_model_registry_singleton_pattern(self):
        reg1 = MLModelRegistry.get_instance()
        reg2 = MLModelRegistry()
        assert reg1 is reg2
        rf_model = reg1.get_model("risk_rf_classifier")
        assert rf_model is not None

    def test_financial_health_score_and_risk_classifier_endpoint(
        self, auth_client, historical_transactions
    ):
        res = auth_client.get(reverse("analytics-financial-health"))
        assert res.status_code == status.HTTP_200_OK
        data = res.data["data"]
        assert data["status"] == "OK"
        assert data["meta"]["engine"] == "financial_health_scorer"
        assert 0 <= data["financial_health_score"] <= 100
        assert data["risk_level"] in ("SAFE", "WARNING", "HIGH_RISK_BROKE")
        assert len(data["components"]) >= 1
        assert "strategy_mode" in data["saving_recommendation"]

    def test_export_report_csv_and_xlsx_strategy_pattern(
        self, auth_client, historical_transactions
    ):
        csv_res = auth_client.get(reverse("analytics-export") + "?export_format=csv")
        assert csv_res.status_code == status.HTTP_200_OK
        assert "text/csv" in csv_res["Content-Type"]

        xlsx_res = auth_client.get(reverse("analytics-export") + "?export_format=xlsx")
        assert xlsx_res.status_code == status.HTTP_200_OK
        assert "spreadsheetml" in xlsx_res["Content-Type"]
