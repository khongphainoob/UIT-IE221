"""Test tích hợp API `GET /api/v1/analytics/ml-risk/` (RandomForest train trên Berka, Pha 6)."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

import joblib
import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.finance.engines import RISK_FEATURE_NAMES, MLModelRegistry
from apps.finance.engines.contracts import VN_TZ
from apps.finance.models import UserAccount

ARTIFACT_DIR = Path(__file__).resolve().parents[1] / "artifacts"
REF_PARAMS = {"reference_date": "2026-11-23"}


def _client_for(code: str) -> APIClient:
    user = UserAccount.objects.get(student_code=code)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")
    return client


@pytest.fixture
def seeded(db, tmp_path, monkeypatch):
    # seed_data sinh giao dịch lùi từ thời điểm hiện tại, nên cố định đồng hồ theo REF_PARAMS.
    with monkeypatch.context() as clock:
        clock.setattr(timezone, "now", lambda: datetime(2026, 11, 23, 12, 0, tzinfo=VN_TZ))
        call_command("seed_data", reset=True, seed=221, csv_path=str(tmp_path / "seed.csv"), verbosity=0)


def test_artifact_matches_manifest_and_feature_contract() -> None:
    """File model đúng sha256 trong manifest, cùng danh sách đặc trưng với code và RF thắng các baseline."""
    manifest = json.loads((ARTIFACT_DIR / "risk_rf_berka.manifest.json").read_text(encoding="utf-8"))
    artifact = ARTIFACT_DIR / manifest["artifact"]
    assert hashlib.sha256(artifact.read_bytes()).hexdigest() == manifest["sha256"]
    assert tuple(manifest["features"]) == RISK_FEATURE_NAMES

    bundle = joblib.load(artifact)
    assert tuple(bundle["feature_names"]) == RISK_FEATURE_NAMES
    assert 0 < bundle["thresholds"]["warning"] <= bundle["thresholds"]["high"] < 1

    cv = manifest["cv_metrics"]
    rf = cv["random_forest"]["roc_auc_mean"]
    assert rf > cv["logistic_regression"]["roc_auc_mean"]
    assert rf > cv["single_feature_rule"]["roc_auc_mean"]


@pytest.mark.django_db
class TestMLRiskAPI:
    def test_requires_authentication(self, api_client) -> None:
        assert api_client.get(reverse("analytics-ml-risk")).status_code == status.HTTP_401_UNAUTHORIZED

    def test_new_user_with_short_history_gets_insufficient_data(self, auth_client, historical_transactions) -> None:
        res = auth_client.get(reverse("analytics-ml-risk"))
        assert res.status_code == status.HTTP_200_OK
        data = res.data["data"]
        assert data["status"] == "INSUFFICIENT_DATA"
        assert data["risk_probability"] is None

    def test_invalid_reference_date_returns_400(self, auth_client) -> None:
        res = auth_client.get(reverse("analytics-ml-risk"), {"reference_date": "23-11-2026"})
        assert res.status_code == status.HTTP_400_BAD_REQUEST

    def test_missing_artifact_returns_503(self, auth_client, seeded, monkeypatch) -> None:
        def _missing(self, model_name):
            raise FileNotFoundError(model_name)

        monkeypatch.setattr(MLModelRegistry, "get_model", _missing)
        res = _client_for("24520002").get(reverse("analytics-ml-risk"), REF_PARAMS)
        assert res.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert res.data["error_code"] == "model_unavailable"

    def test_seed_students_get_real_model_predictions(self, seeded) -> None:
        """6 SV seed đều đủ dữ liệu; SV có số dư gần cạn (24520002) bị xếp rủi ro cao hơn SV 24520001."""
        probabilities = {}
        for code in ("24520001", "24520002", "24520003", "24520004", "24520005", "24520006"):
            res = _client_for(code).get(reverse("analytics-ml-risk"), REF_PARAMS)
            assert res.status_code == status.HTTP_200_OK
            data = res.data["data"]
            assert data["status"] == "OK"
            assert data["meta"]["engine"] == "ml_risk_classifier"
            assert 0.0 <= data["risk_probability"] <= 1.0
            assert data["risk_level"] in ("SAFE", "WARNING", "HIGH_RISK_BROKE")
            assert set(data["features"]) == set(RISK_FEATURE_NAMES)
            assert data["model_info"]["algorithm"] == "random_forest"
            probabilities[code] = data["risk_probability"]
        assert probabilities["24520002"] > probabilities["24520001"]

    def test_user_id_query_param_cannot_read_other_student(self, seeded) -> None:
        own = _client_for("24520001").get(reverse("analytics-ml-risk"), REF_PARAMS).data["data"]
        other_id = str(UserAccount.objects.get(student_code="24520002").id)
        spoofed = _client_for("24520001").get(
            reverse("analytics-ml-risk"), {**REF_PARAMS, "user_id": other_id}
        ).data["data"]
        assert spoofed["risk_probability"] == own["risk_probability"]
        assert spoofed["features"] == own["features"]

    def test_query_count_is_bounded(self, seeded, django_assert_max_num_queries) -> None:
        client = _client_for("24520001")
        with django_assert_max_num_queries(5):
            res = client.get(reverse("analytics-ml-risk"), REF_PARAMS)
        assert res.status_code == status.HTTP_200_OK

    def test_endpoint_is_documented_in_openapi(self, api_client) -> None:
        schema = api_client.get(reverse("schema"), {"format": "json"})
        assert "/api/v1/analytics/ml-risk/" in schema.json()["paths"]
