"""
Analytics & Machine Learning Response Serializers (OpenAPI 3 / Swagger Documentation).
"""
from rest_framework import serializers


class BurnRateQuerySerializer(serializers.Serializer):
    """Validate query params cho endpoint dự báo burn-rate."""

    reference_date = serializers.DateField(required=False)
    lookback_days = serializers.IntegerField(required=False, min_value=7, max_value=90, default=30)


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
    """Schema JSON cho kết quả phát hiện bất thường (`AnomalyResult.to_dict()`)."""

    status = serializers.CharField()
    meta = EngineMetaSerializer()
    total_analyzed = serializers.IntegerField()
    anomaly_count = serializers.IntegerField()
    groups = AnomalyGroupStatsSerializer(many=True)
    anomalies = AnomalyItemSerializer(many=True)
    newly_flagged = serializers.ListField(child=serializers.CharField(), required=False)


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
