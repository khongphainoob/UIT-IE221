"""Engine 4 (Pha 6): Dự đoán rủi ro tài chính bằng RandomForest train trên dữ liệu ngân hàng thật Berka.

Vì sao có thêm mô hình học máy bên cạnh Health Score:
    - Health Score là công thức chuyên gia (trọng số do nhóm đặt). Mô hình này HỌC từ 682 khoản vay
      thật của ngân hàng Séc (PKDD'99): hành vi dòng tiền 60 ngày trước khi vay → sau đó có vỡ nợ không.
    - Kiểm chứng chéo 5-fold × 10 lần: RandomForest đạt ROC-AUC ≈ 0,81, vượt LogisticRegression
      (≈ 0,75) và luật 1 ngưỡng tốt nhất (≈ 0,69). Số liệu chính xác nằm trong
      `artifacts/risk_rf_berka.manifest.json` (do script huấn luyện ghi ra).
Giới hạn (bắt buộc hiển thị cho người dùng):
    - Khác miền dữ liệu: người vay Séc 1993–1998 ≠ sinh viên Việt Nam. Kết quả chỉ là TÍN HIỆU THAM KHẢO.
    - Nhãn "vỡ nợ khoản vay" chỉ gần đúng với "khó khăn tài chính" của sinh viên.
"""
from __future__ import annotations

from collections.abc import Set as AbstractSet
from datetime import date, timedelta, tzinfo
from decimal import Decimal
from typing import Any, ClassVar, Final, Mapping

import pandas as pd

from apps.finance.engines.base_analyzer import BaseFinancialAnalyzer
from apps.finance.engines.contracts import (
    AnalysisStatus,
    EngineMeta,
    MLRiskFactor,
    MLRiskResult,
    ModelProvider,
    RiskLevel,
    VN_TZ,
)
from apps.finance.engines.exceptions import InvalidEngineInputError
from apps.finance.engines.risk_features import (
    DEFAULT_RISK_WINDOW_DAYS,
    RISK_FEATURE_DESCRIPTIONS,
    RISK_FEATURE_NAMES,
    RiskFeatureVector,
    compute_risk_features,
)
from apps.finance.engines.validation import DEFAULT_REQUIRED_COLUMNS

DEFAULT_RISK_MODEL_NAME: Final[str] = "risk_rf_berka"
DEFAULT_MIN_HISTORY_DAYS: Final[int] = 30
MAX_RISK_FACTORS: Final[int] = 3
REQUIRED_BUNDLE_KEYS: Final[frozenset[str]] = frozenset(
    {"model", "feature_names", "thresholds", "good_medians", "bad_medians", "feature_importances", "info"}
)
DISCLAIMER: Final[str] = (
    "Tín hiệu tham khảo từ mô hình RandomForest học trên dữ liệu ngân hàng thật Berka (Séc, 1993–1998). "
    "Dữ liệu huấn luyện khác với sinh viên Việt Nam nên không dùng để kết luận thay cho Điểm Sức khỏe Tài chính."
)


class MLRiskClassifier(BaseFinancialAnalyzer[MLRiskResult]):
    """Phân loại rủi ro tài chính (`SAFE` / `WARNING` / `HIGH_RISK_BROKE`) bằng mô hình đã huấn luyện.

    Vì sao nhận `model_provider` qua constructor (Dependency Injection):
        Engine không tự đọc file; API truyền Singleton `MLModelRegistry`, còn unit test truyền
        `FakeModelProvider` trả về mô hình giả. Nhờ vậy engine vẫn là Python thuần, test không cần
        file `.joblib` hay Django.
    Gói mô hình (`bundle`) do `scripts/research/train_risk_berka.py` lưu là dict gồm:
        `model` (có `predict_proba`, `classes_`), `feature_names`, `thresholds` (`warning`, `high`),
        `good_medians`, `bad_medians`, `feature_importances`, `info` (nguồn dữ liệu, chỉ số CV...).
    """

    name: ClassVar[str] = "ml_risk_classifier"
    version: ClassVar[str] = "1.0.0"
    required_columns: ClassVar[frozenset[str]] = DEFAULT_REQUIRED_COLUMNS | {"transaction_type"}

    def __init__(
        self,
        *,
        reference_date: date,
        tz: tzinfo = VN_TZ,
        current_balance: Decimal | float,
        model_provider: ModelProvider,
        fixed_category_ids: AbstractSet[str] = frozenset(),
        model_name: str = DEFAULT_RISK_MODEL_NAME,
        window_days: int = DEFAULT_RISK_WINDOW_DAYS,
        min_history_days: int = DEFAULT_MIN_HISTORY_DAYS,
    ) -> None:
        super().__init__(reference_date=reference_date, tz=tz)
        errors: list[dict[str, Any]] = []
        if not isinstance(model_provider, ModelProvider):
            errors.append({"row": None, "field": "model_provider", "message": "model_provider phải có hàm get_model()."})
        if isinstance(window_days, bool) or not isinstance(window_days, int) or window_days < 14:
            errors.append({"row": None, "field": "window_days", "message": "window_days phải là số nguyên >= 14."})
        if (
            isinstance(min_history_days, bool)
            or not isinstance(min_history_days, int)
            or not (1 <= min_history_days <= window_days if isinstance(window_days, int) else False)
        ):
            errors.append({"row": None, "field": "min_history_days", "message": "min_history_days phải trong [1, window_days]."})
        try:
            balance = float(current_balance)
        except (TypeError, ValueError):
            balance = float("nan")
        if isinstance(current_balance, bool) or balance != balance or balance in (float("inf"), float("-inf")):
            errors.append({"row": None, "field": "current_balance", "message": "current_balance phải là số hữu hạn."})
        if errors:
            raise InvalidEngineInputError(errors)

        self._current_balance: float = balance
        self._model_provider: ModelProvider = model_provider
        self._fixed_category_ids: frozenset[str] = frozenset(str(c).strip() for c in fixed_category_ids)
        self._model_name: str = model_name
        self._window_days: int = window_days
        self._min_history_days: int = min_history_days

    @property
    def window_days(self) -> int:
        """Độ dài cửa sổ trích đặc trưng (phải trùng lúc huấn luyện, mặc định 60 ngày)."""
        return self._window_days

    @property
    def model_name(self) -> str:
        """Tên artifact `.joblib` được nạp qua `model_provider`."""
        return self._model_name

    def _params(self) -> dict[str, Any]:
        return {
            "model_name": self._model_name,
            "window_days": self._window_days,
            "min_history_days": self._min_history_days,
            "n_fixed_categories": len(self._fixed_category_ids),
        }

    def _features(self, df: pd.DataFrame) -> RiskFeatureVector:
        return compute_risk_features(
            df,
            current_balance=self._current_balance,
            reference_date=self.reference_date,
            tz=self.tz,
            window_days=self._window_days,
            fixed_category_ids=self._fixed_category_ids,
        )

    def _meta(self, df: pd.DataFrame, method: str, warnings: tuple[str, ...] = ()) -> EngineMeta:
        return EngineMeta(
            engine=self.name,
            version=self.version,
            method=method,
            params=self._params(),
            reference_date=self.reference_date,
            window_start=self.reference_date - timedelta(days=self._window_days - 1),
            window_end=self.reference_date,
            n_input_rows=len(df),
            warnings=self.get_validation_warnings(df) + warnings,
        )

    def preprocess(self, df: pd.DataFrame) -> pd.DataFrame:
        """Giữ giao dịch Thu/Chi (bỏ chuyển khoản nội bộ) — phần tính toán nằm ở `compute_risk_features`."""
        if df.empty:
            return df
        tx_type = df["transaction_type"].astype(str).str.strip().str.upper()
        out = df.loc[tx_type.isin(("INCOME", "EXPENSE"))].copy()
        out.attrs = dict(df.attrs)
        return out

    def has_enough_data(self, df: pd.DataFrame) -> bool:
        """Cần lịch sử >= `min_history_days` ngày và có ít nhất 1 khoản thu trong cửa sổ."""
        features = self._features(df)
        return features.history_days >= self._min_history_days and features.income_total > 0

    def insufficient_result(self, df: pd.DataFrame) -> MLRiskResult:
        features = self._features(df)
        reasons = []
        if features.history_days < self._min_history_days:
            reasons.append(
                f"Mới có {features.history_days} ngày lịch sử, cần tối thiểu {self._min_history_days} ngày."
            )
        if features.income_total <= 0:
            reasons.append(f"Chưa có khoản thu nào trong {self._window_days} ngày gần nhất.")
        return MLRiskResult(
            status=AnalysisStatus.INSUFFICIENT_DATA,
            meta=self._meta(df, "insufficient_data", tuple(reasons)),
            risk_probability=None,
            risk_level=None,
            features={},
            risk_factors=(),
            model_info={},
            disclaimer=DISCLAIMER,
        )

    def _load_bundle(self) -> Mapping[str, Any]:
        bundle = self._model_provider.get_model(self._model_name)
        if not isinstance(bundle, Mapping) or not REQUIRED_BUNDLE_KEYS.issubset(bundle.keys()):
            raise InvalidEngineInputError(
                [{"row": None, "field": "model", "message": f"Artifact '{self._model_name}' sai cấu trúc gói mô hình."}]
            )
        if tuple(bundle["feature_names"]) != RISK_FEATURE_NAMES:
            raise InvalidEngineInputError(
                [{"row": None, "field": "model", "message": "Danh sách đặc trưng của artifact khác với code hiện tại."}]
            )
        return bundle

    @staticmethod
    def _level(probability: float, thresholds: Mapping[str, float]) -> RiskLevel:
        if probability >= float(thresholds["high"]):
            return RiskLevel.HIGH_RISK_BROKE
        if probability >= float(thresholds["warning"]):
            return RiskLevel.WARNING
        return RiskLevel.SAFE

    @staticmethod
    def _factors(values: Mapping[str, float], bundle: Mapping[str, Any]) -> tuple[MLRiskFactor, ...]:
        """Chọn tối đa 3 đặc trưng đang gần trung vị nhóm vỡ nợ hơn nhóm tốt, ưu tiên đặc trưng quan trọng."""
        candidates: list[MLRiskFactor] = []
        for name in RISK_FEATURE_NAMES:
            good, bad = float(bundle["good_medians"][name]), float(bundle["bad_medians"][name])
            value = float(values[name])
            if good == bad or abs(value - bad) >= abs(value - good):
                continue
            candidates.append(
                MLRiskFactor(
                    name=name,
                    value=round(value, 4),
                    good_median=round(good, 4),
                    bad_median=round(bad, 4),
                    importance=round(float(bundle["feature_importances"][name]), 4),
                    description=RISK_FEATURE_DESCRIPTIONS[name],
                )
            )
        candidates.sort(key=lambda f: f.importance, reverse=True)
        return tuple(candidates[:MAX_RISK_FACTORS])

    def compute(self, df: pd.DataFrame) -> MLRiskResult:
        features = self._features(df)
        bundle = self._load_bundle()
        model = bundle["model"]
        X = pd.DataFrame([features.values], columns=list(RISK_FEATURE_NAMES))
        classes = list(getattr(model, "classes_", [0, 1]))
        probability = float(model.predict_proba(X)[0][classes.index(1)])
        return MLRiskResult(
            status=AnalysisStatus.OK,
            meta=self._meta(df, str(bundle["info"].get("algorithm", "random_forest"))),
            risk_probability=round(probability, 4),
            risk_level=self._level(probability, bundle["thresholds"]),
            features={k: round(v, 4) for k, v in features.values.items()},
            risk_factors=self._factors(features.values, bundle),
            model_info=dict(bundle["info"]) | {"thresholds": dict(bundle["thresholds"])},
            disclaimer=DISCLAIMER,
        )
