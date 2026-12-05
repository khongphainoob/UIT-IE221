"""Unit test thuần Python cho `MLRiskClassifier` dùng `FakeModelProvider` (không cần file .joblib/Django)."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from apps.finance.engines.contracts import AnalysisStatus, RiskLevel
from apps.finance.engines.exceptions import InvalidEngineInputError
from apps.finance.engines.ml_risk import MLRiskClassifier
from apps.finance.engines.risk_features import RISK_FEATURE_NAMES

REF = date(2026, 11, 30)


class FixedProbaModel:
    """Mô hình giả: luôn trả cùng một xác suất vỡ nợ và ghi lại đầu vào để kiểm tra thứ tự cột."""

    classes_ = np.array([0, 1])

    def __init__(self, probability: float) -> None:
        self.probability = probability
        self.seen_columns: list[str] = []

    def predict_proba(self, X):
        self.seen_columns = list(X.columns)
        return np.array([[1 - self.probability, self.probability]])


class FakeModelProvider:
    def __init__(self, bundle) -> None:
        self.bundle = bundle
        self.calls = 0

    def get_model(self, model_name: str):
        self.calls += 1
        return self.bundle


def _bundle(probability: float, **overrides):
    bundle = {
        "model": FixedProbaModel(probability),
        "feature_names": list(RISK_FEATURE_NAMES),
        "thresholds": {"warning": 0.15, "high": 0.35},
        "good_medians": {name: 1.0 for name in RISK_FEATURE_NAMES} | {"min_balance_months": 1.0},
        "bad_medians": {name: 1.0 for name in RISK_FEATURE_NAMES} | {"min_balance_months": 0.1},
        "feature_importances": {name: 0.1 for name in RISK_FEATURE_NAMES} | {"min_balance_months": 0.2},
        "info": {"algorithm": "random_forest", "cv_roc_auc": 0.8},
    }
    bundle.update(overrides)
    return bundle


def _records(days: int = 45, income: float = 3_000_000, daily_spend: float = 90_000) -> list[dict]:
    start = REF - timedelta(days=days - 1)
    rows = [
        {"id": "inc", "amount": income, "transaction_date": f"{start.isoformat()}T08:00:00+07:00",
         "transaction_type": "INCOME"}
    ]
    for i in range(days):
        d = start + timedelta(days=i)
        rows.append({"id": f"e{i}", "amount": daily_spend, "transaction_date": f"{d.isoformat()}T12:00:00+07:00",
                     "transaction_type": "EXPENSE"})
    return rows


def _classifier(provider, balance: float = 50_000, **kwargs) -> MLRiskClassifier:
    return MLRiskClassifier(reference_date=REF, current_balance=balance, model_provider=provider, **kwargs)


@pytest.mark.parametrize(
    ("probability", "expected"),
    [(0.05, RiskLevel.SAFE), (0.15, RiskLevel.WARNING), (0.34, RiskLevel.WARNING), (0.35, RiskLevel.HIGH_RISK_BROKE)],
)
def test_probability_is_mapped_to_risk_level_by_thresholds(probability, expected) -> None:
    result = _classifier(FakeModelProvider(_bundle(probability))).analyze(_records())
    assert result.status == AnalysisStatus.OK
    assert result.risk_probability == pytest.approx(probability)
    assert result.risk_level == expected


def test_model_receives_features_in_training_order_and_explains_low_balance() -> None:
    bundle = _bundle(0.6)
    result = _classifier(FakeModelProvider(bundle), balance=20_000).analyze(_records())
    assert bundle["model"].seen_columns == list(RISK_FEATURE_NAMES)
    assert set(result.features) == set(RISK_FEATURE_NAMES)
    # Số dư thấp nhất ~0 tháng thu nhập: gần trung vị nhóm vỡ nợ (0,1) hơn nhóm tốt (1,0).
    assert result.risk_factors[0].name == "min_balance_months"
    assert "tham khảo" in result.disclaimer.lower()
    payload = result.to_dict()
    assert payload["risk_level"] == "HIGH_RISK_BROKE"
    assert payload["model_info"]["thresholds"] == {"warning": 0.15, "high": 0.35}


def test_short_history_returns_insufficient_data_without_loading_model() -> None:
    provider = FakeModelProvider(_bundle(0.9))
    result = _classifier(provider).analyze(_records(days=10))
    assert result.status == AnalysisStatus.INSUFFICIENT_DATA
    assert result.risk_probability is None and result.risk_level is None
    assert provider.calls == 0
    assert any("30 ngày" in w for w in result.meta.warnings)


def test_no_income_in_window_returns_insufficient_data() -> None:
    records = [r for r in _records() if r["transaction_type"] != "INCOME"]
    result = _classifier(FakeModelProvider(_bundle(0.9))).analyze(records)
    assert result.status == AnalysisStatus.INSUFFICIENT_DATA


def test_bundle_with_different_feature_list_is_rejected() -> None:
    bad = _bundle(0.5, feature_names=list(reversed(RISK_FEATURE_NAMES)))
    with pytest.raises(InvalidEngineInputError):
        _classifier(FakeModelProvider(bad)).analyze(_records())


def test_bundle_missing_keys_is_rejected() -> None:
    with pytest.raises(InvalidEngineInputError):
        _classifier(FakeModelProvider({"model": FixedProbaModel(0.5)})).analyze(_records())


@pytest.mark.parametrize(
    "kwargs",
    [
        {"model_provider": object()},
        {"window_days": 7},
        {"min_history_days": 0},
        {"current_balance": float("nan")},
    ],
)
def test_invalid_constructor_arguments_are_rejected(kwargs) -> None:
    params = {"reference_date": REF, "current_balance": 0, "model_provider": FakeModelProvider(_bundle(0.1))}
    params.update(kwargs)
    with pytest.raises(InvalidEngineInputError):
        MLRiskClassifier(**params)
