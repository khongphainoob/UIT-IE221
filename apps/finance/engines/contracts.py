"""Contract dữ liệu dùng chung (đầu vào, trạng thái, metadata, kết quả) cho Module 5 Analytics.

Mọi module trong `apps/finance/engines/` đều là Python thuần (không phụ thuộc Django/DRF)
và giao tiếp qua các contract bất biến định nghĩa tại đây.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from types import MappingProxyType
from typing import Any, Final, Mapping, Protocol, runtime_checkable
from zoneinfo import ZoneInfo

# Múi giờ mặc định của ứng dụng được truyền tường minh qua constructor thay vì đọc settings.
VN_TZ: Final[ZoneInfo] = ZoneInfo("Asia/Ho_Chi_Minh")


class AnalysisStatus(str, Enum):
    """Trạng thái chuẩn hóa kết quả phân tích của mọi Engine tài chính.

    Vì sao kế thừa `(str, Enum)`:
        1. Giá trị vừa là `Enum` vừa là `str`, nên `json.dumps()` xử lý trực tiếp
           và phép so sánh `AnalysisStatus.OK == "OK"` cho `True`.
        2. Thay thế các "chuỗi ma thuật" viết tay dễ gõ sai; IDE gợi ý tên và kiểm tra kiểu tĩnh.
    Ý nghĩa từng trạng thái:
        - `OK`: đủ dữ liệu và phép tính hợp lệ.
        - `INSUFFICIENT_DATA`: dữ liệu rỗng hoặc chưa đạt ngưỡng tối thiểu để kết luận.
        - `ZERO_BURN`: không phát sinh chi tiêu biến đổi trong cửa sổ phân tích.
        - `NON_POSITIVE_BALANCE`: số dư khả dụng <= 0 nên không thể dự báo số ngày trụ tiếp.
    """

    OK = "OK"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    ZERO_BURN = "ZERO_BURN"
    NON_POSITIVE_BALANCE = "NON_POSITIVE_BALANCE"


@runtime_checkable
class ModelProvider(Protocol):
    """Giao diện trừu tượng (Protocol) cung cấp mô hình ML đã lưu trên đĩa.

    Vì sao dùng `typing.Protocol`:
        `MLRiskClassifier` chỉ phụ thuộc vào hành vi `get_model(model_name)` thay vì phụ thuộc
        cứng vào lớp `ModelRegistry` cụ thể. Khi viết unit test có thể truyền một
        `FakeModelProvider` nhẹ mà không cần đọc file `.joblib` thật hay đụng Django.
    """

    def get_model(self, model_name: str) -> Any:
        """Trả về mô hình ứng với `model_name`."""
        ...


def _serialize_contract_value(value: Any) -> Any:
    """Chuyển đệ quy giá trị contract thành dạng an toàn cho JSON (`dict`, `list`, nguyên thủy).

    Vì sao:  `json.dumps()` chuẩn của Python không serialize được `date`, `Decimal`,
             `MappingProxyType` hay `dataclass`; tiền VNĐ cần làm tròn tới đồng nguyên.
    Quy tắc:
        - `Enum` -> `.value` (kiểm tra trước `str`).
        - `bool` -> giữ nguyên (kiểm tra trước `int` vì `bool` là lớp con của `int`).
        - `datetime` -> chuỗi ISO-8601 (kiểm tra trước `date` vì `datetime` là lớp con của `date`).
        - `date` -> chuỗi ISO-8601 `YYYY-MM-DD`.
        - `Decimal` -> `int` làm tròn `ROUND_HALF_UP` (VNĐ không có xu).
        - `dataclass` -> `dict` đệ quy theo từng trường.
        - `Mapping` (gồm `MappingProxyType`) -> `dict`.
        - `tuple` / `list` / `frozenset` -> `list`.
    """
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, bool):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if is_dataclass(value) and not isinstance(value, type):
        return {
            field_info.name: _serialize_contract_value(getattr(value, field_info.name))
            for field_info in fields(value)
        }
    if isinstance(value, Mapping):
        return {str(key): _serialize_contract_value(val) for key, val in value.items()}
    if isinstance(value, (tuple, list, frozenset)):
        return [_serialize_contract_value(item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class EngineMeta:
    """Siêu dữ liệu giải trình đi kèm mọi kết quả phân tích (tái lập & minh bạch ngưỡng).

    Vì sao dùng `@dataclass(frozen=True, slots=True)`:
        - `frozen=True`: kết quả và metadata bất biến sau khi tạo, tầng View không sửa nhầm
          và trong test có thể so sánh `==` trực tiếp.
        - `slots=True`: loại bỏ `__dict__` để chặn thêm thuộc tính lạ lúc chạy và tiết kiệm RAM.
        - `MappingProxyType` cho `params`: bịt lỗ hổng "bất biến nông" của `frozen=True`,
          ngăn việc gán `meta.params["k"] = ...` làm biến đổi dict bên trong.
    """

    engine: str
    version: str
    method: str
    params: Mapping[str, Any]
    reference_date: date
    window_start: date | None
    window_end: date | None
    n_input_rows: int
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.params, MappingProxyType):
            object.__setattr__(self, "params", MappingProxyType(dict(self.params)))
        object.__setattr__(self, "warnings", tuple(self.warnings))

    def to_dict(self) -> dict[str, Any]:
        """Chuyển `EngineMeta` thành dictionary an toàn cho `json.dumps()`."""
        return _serialize_contract_value(self)


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    """Lớp contract kết quả cơ sở mà mọi kết quả engine con đều kế thừa.

    Vì sao:  Đảm bảo mọi engine luôn trả tối thiểu `status` (Enum chuẩn) và `meta`
             (phiên bản, phương pháp, tham số, cảnh báo) cùng hàm `to_dict()` thống nhất.
    Input:   `status` (`AnalysisStatus`) và `meta` (`EngineMeta`).
    Output:  Đối tượng bất biến; gọi `.to_dict()` để xuất `dict` JSON-safe cho API/export/log.
    """

    status: AnalysisStatus
    meta: EngineMeta

    def to_dict(self) -> dict[str, Any]:
        """Serialize đệ quy kết quả phân tích sang dictionary an toàn cho JSON."""
        return _serialize_contract_value(self)


@dataclass(frozen=True, slots=True)
class BurnRateResult(AnalysisResult):
    """Contract kết quả đầu ra cho `BurnRateForecaster` (W4.02).

    Vì sao:
        - Chuẩn hóa toàn bộ số dư, tốc độ chi tiêu, so sánh 4 phương pháp, ngày dự báo
          và danh sách giả định tiếng Việt thành một cấu trúc bất biến, tự serialize JSON
          (các trường `Decimal` đổi sang `int` VNĐ qua `to_dict()`).
    Input / Khởi tạo: do `BurnRateForecaster.compute()` hoặc `.insufficient_result()` tạo.
    Output: Mọi trường tiền đều có đơn vị VNĐ; `days_until_exhaustion` và
            `predicted_exhaustion_date` có thể là `None` khi thiếu dữ liệu, `ZERO_BURN`
            hoặc vượt chân trời dự báo 365 ngày (`beyond_horizon`).
    """

    current_balance: Decimal
    pending_fixed_bills: Decimal
    available_balance: Decimal
    days_observed: int
    active_spending_days: int
    daily_burn_rate: Decimal
    fixed_costs_in_window: Decimal
    method_comparison: Mapping[str, Decimal]
    days_until_exhaustion: int | None
    predicted_exhaustion_date: date | None
    remaining_days_in_month: int
    recommended_daily_limit: Decimal
    is_burn_rate_critical: bool
    daily_trend: tuple[Mapping[str, Any], ...]
    assumptions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.method_comparison, MappingProxyType):
            object.__setattr__(
                self, "method_comparison", MappingProxyType(dict(self.method_comparison))
            )
        frozen_trend = tuple(
            item if isinstance(item, MappingProxyType) else MappingProxyType(dict(item))
            for item in self.daily_trend
        )
        object.__setattr__(self, "daily_trend", frozen_trend)
        object.__setattr__(self, "assumptions", tuple(self.assumptions))


class RiskLevel(str, Enum):
    """Mức độ rủi ro tài chính ánh xạ trực tiếp từ dải điểm Financial Health Score (D2)."""

    SAFE = "SAFE"
    WARNING = "WARNING"
    HIGH_RISK_BROKE = "HIGH_RISK_BROKE"


@dataclass(frozen=True, slots=True)
class AnomalyGroupStats:
    """Thống kê cơ sở của một nhóm so sánh (danh mục hoặc toàn bộ user) cho Anomaly Detector."""

    category: str
    n: int
    median: Decimal
    mad: Decimal
    q1: Decimal
    q3: Decimal
    upper_fence: Decimal
    comparison_group: str


@dataclass(frozen=True, slots=True)
class AnomalyFinding:
    """Thông tin chi tiết một giao dịch bị gắn cờ bất thường kèm lý do giải thích tiếng Việt."""

    id: str
    amount: Decimal
    category: str
    transaction_date: str
    robust_z: float | None
    anomaly_score: float
    upper_fence: Decimal
    comparison_group: str
    reason: str


@dataclass(frozen=True, slots=True)
class AnomalyCandidateEvaluation:
    """Kết quả chấm điểm real-time một giao dịch ứng viên khi vừa phát sinh (không chứa chính nó trong lịch sử)."""

    is_anomaly: bool
    anomaly_score: float
    robust_z: float | None
    upper_fence: Decimal | None
    comparison_group: str | None
    reason: str | None
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "warnings", tuple(self.warnings))


@dataclass(frozen=True, slots=True)
class AnomalyResult(AnalysisResult):
    """Contract kết quả đầu ra cho `SpendingAnomalyDetector` (W4.03)."""

    total_analyzed: int
    anomaly_count: int
    groups: tuple[AnomalyGroupStats, ...]
    anomalies: tuple[AnomalyFinding, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "groups", tuple(self.groups))
        object.__setattr__(self, "anomalies", tuple(self.anomalies))


@dataclass(frozen=True, slots=True)
class HealthComponentScore:
    """Chi tiết một thành phần trong Financial Health Score để minh bạch cách tính điểm."""

    name: str
    raw_value: float
    score: float
    weight: float
    weighted_contribution: float
    description: str


@dataclass(frozen=True, slots=True)
class HealthScoreResult(AnalysisResult):
    """Contract kết quả đầu ra cho `FinancialHealthScorer` (W4.03)."""

    financial_health_score: int
    risk_level: RiskLevel
    components: tuple[HealthComponentScore, ...]
    spending_structure: Mapping[str, Any]
    saving_recommendation: Mapping[str, Any]

    def __post_init__(self) -> None:
        object.__setattr__(self, "components", tuple(self.components))
        if not isinstance(self.spending_structure, MappingProxyType):
            object.__setattr__(
                self,
                "spending_structure",
                MappingProxyType(dict(self.spending_structure)),
            )
        if not isinstance(self.saving_recommendation, MappingProxyType):
            object.__setattr__(
                self,
                "saving_recommendation",
                MappingProxyType(dict(self.saving_recommendation)),
            )


@dataclass(frozen=True, slots=True)
class MLRiskFactor:
    """Một đặc trưng đang "giống nhóm vỡ nợ" trong dữ liệu huấn luyện (giải thích cho người dùng).

    - `value`: giá trị đặc trưng của sinh viên.
    - `good_median` / `bad_median`: trung vị của nhóm trả nợ tốt / vỡ nợ trong tập Berka.
    - `importance`: độ quan trọng toàn cục của đặc trưng trong RandomForest (tổng = 1).
    """

    name: str
    value: float
    good_median: float
    bad_median: float
    importance: float
    description: str


@dataclass(frozen=True, slots=True)
class MLRiskResult(AnalysisResult):
    """Contract kết quả đầu ra cho `MLRiskClassifier` (Pha 6 — RandomForest train trên Berka).

    Vì sao tách khỏi `HealthScoreResult`:
        Đây là **tín hiệu tham khảo** từ mô hình học máy (học trên dữ liệu ngân hàng thật nhưng
        khác miền với sinh viên), còn Health Score là công thức minh bạch. Tách 2 contract giúp
        API và giao diện hiển thị rõ đâu là quy tắc, đâu là dự đoán của mô hình.
    Output: `risk_probability` là xác suất (0..1) thuộc nhóm "rủi ro tài chính cao" theo mô hình;
            `None` khi thiếu dữ liệu.
    """

    risk_probability: float | None
    risk_level: RiskLevel | None
    features: Mapping[str, float]
    risk_factors: tuple[MLRiskFactor, ...]
    model_info: Mapping[str, Any]
    disclaimer: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "risk_factors", tuple(self.risk_factors))
        for field_name in ("features", "model_info"):
            value = getattr(self, field_name)
            if not isinstance(value, MappingProxyType):
                object.__setattr__(self, field_name, MappingProxyType(dict(value)))
