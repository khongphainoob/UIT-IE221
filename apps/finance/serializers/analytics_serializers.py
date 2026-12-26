"""Analytics & ML Serving Serializers (Query validation + OpenAPI 3 / Swagger schemas)."""
from __future__ import annotations

from rest_framework import serializers

from apps.finance.services.analytics_service import MAX_DATE_RANGE_DAYS


# =============================================================================
# 1. Query / Request Serializers (tuyệt đối không khai báo trường user_id — CS13)
# =============================================================================


def validate_analysis_year(value):
    """Chặn ngày quá xa (VD 0001-01-01) vì engine cần lùi hoặc tiến thêm tới 365 ngày."""
    if not 2000 <= value.year <= 2100:
        raise serializers.ValidationError("Năm phải nằm trong khoảng 2000 đến 2100.")


class DateRangeQuerySerializer(serializers.Serializer):
    """Kiểm tra khoảng ngày phân tích `start_date`, `end_date`, `reference_date`."""

    start_date = serializers.DateField(
        required=False,
        validators=[validate_analysis_year],
        help_text="Ngày bắt đầu lọc (YYYY-MM-DD, tùy chọn; mặc định lùi 29 ngày).",
    )
    end_date = serializers.DateField(
        required=False,
        validators=[validate_analysis_year],
        help_text="Ngày kết thúc lọc (YYYY-MM-DD, tùy chọn; mặc định là hôm nay).",
    )
    reference_date = serializers.DateField(
        required=False,
        validators=[validate_analysis_year],
        help_text="Ngày tham chiếu cố định để tái lập kết quả demo (YYYY-MM-DD).",
    )

    def validate(self, attrs):
        start_date = attrs.get("start_date")
        end_date = attrs.get("end_date")
        reference_date = attrs.get("reference_date")
        effective_end = end_date or reference_date

        if start_date is not None and effective_end is not None:
            if start_date > effective_end:
                raise serializers.ValidationError(
                    {"start_date": "start_date phải nhỏ hơn hoặc bằng end_date."}
                )
            if (effective_end - start_date).days > MAX_DATE_RANGE_DAYS:
                raise serializers.ValidationError(
                    {
                        "end_date": (
                            f"Khoảng thời gian không được vượt quá {MAX_DATE_RANGE_DAYS} ngày."
                        )
                    }
                )
        return attrs


class AnomalyScanRequestSerializer(DateRangeQuerySerializer):
    """Schema body/query cho `POST /api/v1/analytics/anomalies/scan/`."""


class BurnRateQuerySerializer(serializers.Serializer):
    """Validate query params cho endpoint dự báo burn-rate."""

    reference_date = serializers.DateField(
        required=False,
        validators=[validate_analysis_year],
        help_text="Ngày tham chiếu cố định (YYYY-MM-DD, tùy chọn).",
    )
    lookback_days = serializers.IntegerField(
        required=False,
        min_value=7,
        max_value=90,
        default=30,
        help_text="Số ngày cửa sổ quan sát quá khứ (từ 7 đến 90, mặc định 30).",
    )


class FinancialHealthQuerySerializer(serializers.Serializer):
    """Validate query params cho endpoint Điểm Sức khỏe Tài chính theo tháng."""

    month = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=12,
        help_text="Tháng cần chấm điểm (1–12, mặc định tháng hiện tại).",
    )
    year = serializers.IntegerField(
        required=False,
        min_value=2020,
        max_value=2100,
        help_text="Năm cần chấm điểm (2020–2100, mặc định năm hiện tại).",
    )
    reference_date = serializers.DateField(
        required=False,
        validators=[validate_analysis_year],
        help_text="Ngày tham chiếu cố định trong tháng (YYYY-MM-DD, tùy chọn).",
    )


class ExportReportQuerySerializer(DateRangeQuerySerializer):
    """Validate query params cho endpoint xuất báo cáo CSV/Excel."""

    export_format = serializers.ChoiceField(
        choices=[("csv", "CSV"), ("xlsx", "Excel")],
        default="csv",
        required=False,
        help_text="Định dạng file xuất: `csv` (mặc định) hoặc `xlsx`.",
    )


# =============================================================================
# 2. Response Data Serializers
# =============================================================================


class EngineMetaSerializer(serializers.Serializer):
    """Metadata chuẩn hóa đi kèm mọi kết quả Engine."""

    engine = serializers.CharField()
    version = serializers.CharField()
    method = serializers.CharField()
    params = serializers.DictField()
    reference_date = serializers.DateField()
    window_start = serializers.DateField(allow_null=True)
    window_end = serializers.DateField(allow_null=True)
    n_input_rows = serializers.IntegerField()
    warnings = serializers.ListField(child=serializers.CharField())


class DailyBurnTrendItemSerializer(serializers.Serializer):
    date = serializers.CharField()
    daily_variable = serializers.IntegerField()
    ewm_7 = serializers.IntegerField()


class BurnRateResponseSerializer(serializers.Serializer):
    """Schema JSON cho kết quả dự báo ngày cạn tiền (`BurnRateResult.to_dict()`)."""

    status = serializers.CharField()
    meta = EngineMetaSerializer()
    current_balance = serializers.IntegerField()
    pending_fixed_bills = serializers.IntegerField()
    available_balance = serializers.IntegerField()
    days_observed = serializers.IntegerField()
    active_spending_days = serializers.IntegerField()
    daily_burn_rate = serializers.IntegerField()
    fixed_costs_in_window = serializers.IntegerField()
    method_comparison = serializers.DictField(child=serializers.IntegerField())
    days_until_exhaustion = serializers.IntegerField(allow_null=True)
    predicted_exhaustion_date = serializers.CharField(allow_null=True)
    remaining_days_in_month = serializers.IntegerField()
    recommended_daily_limit = serializers.IntegerField()
    is_burn_rate_critical = serializers.BooleanField()
    daily_trend = DailyBurnTrendItemSerializer(many=True)
    assumptions = serializers.ListField(child=serializers.CharField())


class AnomalyGroupStatsSerializer(serializers.Serializer):
    category = serializers.CharField()
    n = serializers.IntegerField()
    median = serializers.IntegerField()
    mad = serializers.IntegerField()
    q1 = serializers.IntegerField()
    q3 = serializers.IntegerField()
    upper_fence = serializers.IntegerField()
    comparison_group = serializers.CharField()


class AnomalyItemSerializer(serializers.Serializer):
    id = serializers.CharField()
    amount = serializers.IntegerField()
    category = serializers.CharField()
    transaction_date = serializers.CharField(allow_null=True)
    robust_z = serializers.FloatField(allow_null=True)
    anomaly_score = serializers.FloatField()
    upper_fence = serializers.IntegerField()
    comparison_group = serializers.CharField()
    reason = serializers.CharField()


class AnomalyReportResponseSerializer(serializers.Serializer):
    """Schema JSON cho kết quả phát hiện bất thường chỉ đọc (`GET /anomalies/`)."""

    status = serializers.CharField()
    meta = EngineMetaSerializer()
    total_analyzed = serializers.IntegerField()
    anomaly_count = serializers.IntegerField()
    groups = AnomalyGroupStatsSerializer(many=True)
    anomalies = AnomalyItemSerializer(many=True)


class AnomalyScanResponseSerializer(AnomalyReportResponseSerializer):
    """Schema JSON cho kết quả quét & gắn cờ idempotent (`POST /anomalies/scan/`)."""

    newly_flagged = serializers.ListField(child=serializers.CharField())


class HealthComponentScoreSerializer(serializers.Serializer):
    name = serializers.CharField()
    raw_value = serializers.FloatField()
    score = serializers.FloatField()
    weight = serializers.FloatField()
    weighted_contribution = serializers.FloatField()
    description = serializers.CharField()


class FinancialHealthResponseSerializer(serializers.Serializer):
    """Schema JSON cho kết quả Sức khỏe Tài chính (`HealthScoreResult.to_dict()`)."""

    status = serializers.CharField()
    meta = EngineMetaSerializer()
    financial_health_score = serializers.IntegerField()
    risk_level = serializers.CharField()
    components = HealthComponentScoreSerializer(many=True)
    spending_structure = serializers.DictField()
    saving_recommendation = serializers.DictField()


class MLRiskQuerySerializer(serializers.Serializer):
    """Validate query params cho endpoint dự đoán rủi ro bằng mô hình RandomForest (Berka)."""

    reference_date = serializers.DateField(
        required=False,
        validators=[validate_analysis_year],
        help_text="Ngày tham chiếu (YYYY-MM-DD, mặc định hôm nay); đặc trưng lấy từ 60 ngày kết thúc tại ngày này.",
    )


class MLRiskFactorSerializer(serializers.Serializer):
    name = serializers.CharField()
    value = serializers.FloatField()
    good_median = serializers.FloatField()
    bad_median = serializers.FloatField()
    importance = serializers.FloatField()
    description = serializers.CharField()


class MLRiskResponseSerializer(serializers.Serializer):
    """Schema JSON cho kết quả `MLRiskResult.to_dict()` (tín hiệu tham khảo từ mô hình học máy)."""

    status = serializers.CharField()
    meta = EngineMetaSerializer()
    risk_probability = serializers.FloatField(allow_null=True)
    risk_level = serializers.CharField(allow_null=True)
    features = serializers.DictField(child=serializers.FloatField())
    risk_factors = MLRiskFactorSerializer(many=True)
    model_info = serializers.DictField()
    disclaimer = serializers.CharField()


class SpendingStructureSummarySerializer(serializers.Serializer):
    total_spent = serializers.IntegerField()
    essential_spent = serializers.IntegerField()
    non_essential_spent = serializers.IntegerField()
    essential_percentage = serializers.FloatField()
    non_essential_percentage = serializers.FloatField()
    transaction_count = serializers.IntegerField()


class SpendingCategoryItemSerializer(serializers.Serializer):
    category = serializers.CharField()
    is_essential = serializers.BooleanField()
    transaction_count = serializers.IntegerField()
    amount = serializers.IntegerField()
    percentage = serializers.FloatField()


class SpendingWeekItemSerializer(serializers.Serializer):
    week_start = serializers.CharField()
    essential = serializers.IntegerField()
    non_essential = serializers.IntegerField()
    total = serializers.IntegerField()


class SpendingStructureResponseSerializer(serializers.Serializer):
    """Schema JSON cho cơ cấu chi tiêu Essential vs Non-essential (`GET /spending-structure/`)."""

    status = serializers.CharField()
    meta = EngineMetaSerializer()
    summary = SpendingStructureSummarySerializer()
    by_category = SpendingCategoryItemSerializer(many=True)
    by_week = SpendingWeekItemSerializer(many=True)


# =============================================================================
# 3. Swagger Envelope Helpers (khớp `APIResponse` & `custom_exception_handler`)
# =============================================================================


class ErrorDetailBodySerializer(serializers.Serializer):
    """Cấu trúc trường `error` bên trong response lỗi chuẩn."""

    code = serializers.CharField()
    message = serializers.CharField()
    details = serializers.JSONField(allow_null=True)


class ErrorEnvelopeSerializer(serializers.Serializer):
    """Envelope chuẩn cho mọi phản hồi lỗi HTTP 400 / 401."""

    success = serializers.BooleanField(default=False)
    status = serializers.CharField(default="error")
    error_code = serializers.CharField()
    message = serializers.CharField()
    error = ErrorDetailBodySerializer()


_ENVELOPE_CACHE: dict[str, type[serializers.Serializer]] = {}


def envelope(
    data_serializer_cls: type[serializers.Serializer],
    *,
    name: str | None = None,
) -> type[serializers.Serializer]:
    """Bọc một Data Serializer vào chuẩn `{"success", "status", "message", "data"}` cho Swagger."""
    cls_name = name or f"{data_serializer_cls.__name__}Envelope"
    if cls_name not in _ENVELOPE_CACHE:
        _ENVELOPE_CACHE[cls_name] = type(
            cls_name,
            (serializers.Serializer,),
            {
                "success": serializers.BooleanField(default=True),
                "status": serializers.CharField(default="success"),
                "message": serializers.CharField(),
                "data": data_serializer_cls(),
            },
        )
    return _ENVELOPE_CACHE[cls_name]
