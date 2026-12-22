"""
Budget, RecurringBill, and AlertLog Serializers (DRF JSON Template Layer).
"""
from rest_framework import serializers
from apps.finance.models import BudgetAlertLog, ExpenseCategory, MonthlyBudget, RecurringBill


class MonthlyBudgetSerializer(serializers.ModelSerializer):
    """Serializer cho Ngân sách định mức hàng tháng."""

    category_name = serializers.CharField(
        source="category.name", read_only=True, default="Tổng chi tiêu tháng"
    )
    usage_percentage = serializers.FloatField(read_only=True)
    remaining_amount = serializers.DecimalField(
        max_digits=15, decimal_places=2, read_only=True
    )

    class Meta:
        model = MonthlyBudget
        fields = [
            "id",
            "category",
            "category_name",
            "month",
            "year",
            "allocated_amount",
            "spent_amount",
            "remaining_amount",
            "alert_threshold_pct",
            "usage_percentage",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id", "spent_amount", "remaining_amount", "usage_percentage",
            "created_at", "updated_at",
        ]

    def validate_category(self, category):
        if category is None:
            return None
        user = self.context["request"].user
        if category.is_deleted or category.category_type != ExpenseCategory.CategoryType.EXPENSE:
            raise serializers.ValidationError("Danh mục ngân sách phải là danh mục chi còn hoạt động.")
        if category.user_id is not None and category.user_id != user.id:
            raise serializers.ValidationError("Bạn không được sử dụng danh mục của sinh viên khác.")
        return category


class MonthlyBudgetUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = MonthlyBudget
        fields = ["allocated_amount", "alert_threshold_pct"]


class BudgetPeriodSerializer(serializers.Serializer):
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)
    year = serializers.IntegerField(min_value=2020, max_value=2100, required=False)
    category = serializers.UUIDField(required=False)


class MonthlyBudgetResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    data = MonthlyBudgetSerializer()


class MonthlyBudgetListResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    data = MonthlyBudgetSerializer(many=True)


class RecurringBillSerializer(serializers.ModelSerializer):
    """Serializer cho Hóa đơn định kỳ (KTX, 4G, Điện nước)."""

    wallet_name = serializers.CharField(
        source="wallet.name", read_only=True, default=None
    )
    category_name = serializers.CharField(
        source="category.name", read_only=True, default=None
    )

    class Meta:
        model = RecurringBill
        fields = [
            "id",
            "wallet",
            "wallet_name",
            "category",
            "category_name",
            "title",
            "amount",
            "due_day",
            "frequency",
            "auto_deduct",
            "status",
            "last_paid_at",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "last_paid_at", "created_at"]

    def _owner_id(self):
        """Chủ hóa đơn: chủ bản ghi khi cập nhật, người gửi yêu cầu khi tạo mới."""
        if self.instance is not None:
            return self.instance.user_id
        request = self.context.get("request")
        if request is None:
            raise serializers.ValidationError("Thiếu ngữ cảnh người dùng để kiểm tra quyền sở hữu.")
        return request.user.id

    def validate_wallet(self, wallet):
        if wallet is not None and wallet.user_id != self._owner_id():
            raise serializers.ValidationError("Bạn không được sử dụng ví của sinh viên khác.")
        return wallet

    def validate_category(self, category):
        if category is not None and category.user_id is not None and category.user_id != self._owner_id():
            raise serializers.ValidationError("Bạn không được sử dụng danh mục của sinh viên khác.")
        return category


class BudgetAlertLogSerializer(serializers.ModelSerializer):
    """Serializer cho Nhật ký cảnh báo ngân sách & bất thường."""

    class Meta:
        model = BudgetAlertLog
        fields = [
            "id",
            "budget",
            "transaction",
            "alert_type",
            "message",
            "predicted_exhaustion_date",
            "is_read",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "budget",
            "transaction",
            "alert_type",
            "message",
            "predicted_exhaustion_date",
            "created_at",
        ]


class BudgetAlertLogResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    data = BudgetAlertLogSerializer()


class BudgetAlertLogListResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    data = BudgetAlertLogSerializer(many=True)
