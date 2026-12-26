"""
Transaction & Expense Category Serializers (DRF JSON Template Layer).
"""
from datetime import datetime, time
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import serializers
from apps.finance.models import ExpenseCategory, ExpenseTransaction


class ExpenseCategorySerializer(serializers.ModelSerializer):
    """Serializer cho Danh mục Thu / Chi."""

    class Meta:
        model = ExpenseCategory
        fields = [
            "id",
            "name",
            "category_type",
            "is_essential",
            "description",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class ExpenseTransactionSerializer(serializers.ModelSerializer):
    """Serializer hiển thị và tạo mới Giao dịch tài chính."""

    wallet_name = serializers.CharField(source="wallet.name", read_only=True)
    category_name = serializers.CharField(
        source="category.name", read_only=True, default=None
    )

    class Meta:
        model = ExpenseTransaction
        fields = [
            "id",
            "wallet",
            "wallet_name",
            "category",
            "category_name",
            "transaction_type",
            "amount",
            "transaction_date",
            "note",
            "is_anomaly",
            "anomaly_score",
            "created_at",
        ]
        read_only_fields = ["id", "is_anomaly", "anomaly_score", "created_at"]

    def validate_category(self, category):
        if category is None or category.user_id is None:
            return category
        request = self.context.get("request")
        if request is None:
            raise serializers.ValidationError("Thiếu ngữ cảnh người dùng để kiểm tra quyền sở hữu.")
        if category.user_id != request.user.id:
            raise serializers.ValidationError("Bạn không được sử dụng danh mục của sinh viên khác.")
        return category


class FilterDateTimeField(serializers.DateTimeField):
    """Nhận `YYYY-MM-DD` hoặc mốc thời gian ISO 8601.

    Với `end_of_day=True`, giá trị chỉ có ngày được hiểu là 23:59:59 để không bỏ sót
    các giao dịch phát sinh trong ngày cuối của khoảng lọc.
    """

    def __init__(self, *, end_of_day=False, **kwargs):
        self.end_of_day = end_of_day
        super().__init__(**kwargs)

    def to_internal_value(self, value):
        try:
            day = parse_date(value) if isinstance(value, str) else None
        except ValueError:
            day = None  # Ngày không tồn tại (VD 2026-02-30): để DRF báo lỗi định dạng.
        if day is not None:
            clock = time.max if self.end_of_day else time.min
            result = datetime.combine(day, clock, tzinfo=timezone.get_current_timezone())
        else:
            result = super().to_internal_value(value)
        if not 2000 <= result.year <= 2100:
            raise serializers.ValidationError("Năm phải nằm trong khoảng 2000 đến 2100.")
        return result


class TransactionFilterSerializer(serializers.Serializer):
    """Kiểm tra tham số lọc của `GET /transactions/`; tham số để trống được bỏ qua."""

    wallet_id = serializers.UUIDField(required=False)
    category_id = serializers.UUIDField(required=False)
    transaction_type = serializers.ChoiceField(
        choices=ExpenseTransaction.TransactionType.choices, required=False
    )
    start_date = FilterDateTimeField(required=False)
    end_date = FilterDateTimeField(required=False, end_of_day=True)
    min_amount = serializers.DecimalField(max_digits=15, decimal_places=2, required=False)
    max_amount = serializers.DecimalField(max_digits=15, decimal_places=2, required=False)
    is_anomaly = serializers.BooleanField(required=False)
    search = serializers.CharField(required=False)
