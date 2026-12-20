"""
Authentication & User Account Serializers (DRF JSON Template Layer).
"""
from decimal import Decimal
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import serializers
from apps.finance.models import UserAccount


class StudentRegistrationSerializer(serializers.ModelSerializer):
    """Serializer đăng ký tài khoản sinh viên UIT."""

    password = serializers.CharField(
        write_only=True, min_length=6, style={"input_type": "password"}
    )

    class Meta:
        model = UserAccount
        fields = [
            "id",
            "email",
            "student_code",
            "full_name",
            "password",
            "role",
            "monthly_income_limit",
            "dorm_area",
            "created_at",
        ]
        read_only_fields = ["id", "role", "created_at"]
        extra_kwargs = {
            "student_code": {"required": True, "allow_blank": False, "allow_null": False},
        }

    def validate_student_code(self, value):
        if not (len(value) == 8 and value.isdecimal()):
            raise serializers.ValidationError("MSSV phải gồm đúng 8 chữ số.")
        return value

    @staticmethod
    def check_identity(attrs):
        # Xóa mềm vẫn giữ email và MSSV nên phải kiểm tra cả tài khoản đã ẩn.
        if UserAccount.all_objects.filter(
            Q(email__iexact=attrs["email"]) | Q(student_code=attrs["student_code"])
        ).exists():
            raise serializers.ValidationError("Email hoặc MSSV đã được sử dụng.")

    def validate(self, attrs):
        """Kiểm tra định danh trước khi kiểm tra độ mạnh của mật khẩu."""
        attrs["email"] = attrs["email"].lower()
        self.check_identity(attrs)
        self._validate_password(attrs)
        return attrs

    @staticmethod
    def _validate_password(attrs):
        # Dùng đối tượng chưa lưu để Django phát hiện mật khẩu quá giống thông tin cá nhân.
        student = UserAccount(
            email=attrs.get("email", ""),
            student_code=attrs.get("student_code"),
            full_name=attrs.get("full_name", ""),
        )
        try:
            validate_password(attrs["password"], user=student)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages}) from exc

    def create(self, validated_data):
        password = validated_data.pop("password")
        try:
            with transaction.atomic():
                return UserAccount.objects.create_user(password=password, **validated_data)
        except IntegrityError:
            # Một yêu cầu khác có thể vừa đăng ký xong trong lúc ta kiểm tra.
            self.check_identity(validated_data)
            raise


class UserProfileSerializer(serializers.ModelSerializer):
    """Serializer trả về & cập nhật thông tin hồ sơ người dùng."""

    class Meta:
        model = UserAccount
        fields = [
            "id",
            "email",
            "student_code",
            "full_name",
            "role",
            "monthly_income_limit",
            "dorm_area",
            "is_active",
            "created_at",
        ]
        read_only_fields = [
            "id", "email", "student_code", "role", "is_active", "created_at"
        ]


class UserAllowanceUpdateSerializer(serializers.ModelSerializer):
    """Serializer cập nhật trợ cấp tháng (`monthly_income_limit`) và khu vực KTX (`dorm_area`)."""

    monthly_income_limit = serializers.DecimalField(
        max_digits=15,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
    )
    dorm_area = serializers.CharField(max_length=120, required=False, allow_blank=True)

    class Meta:
        model = UserAccount
        fields = ["monthly_income_limit", "dorm_area", "full_name"]


class RegistrationResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField(default=True)
    data = StudentRegistrationSerializer()


class ProfileResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField(default=True)
    data = UserProfileSerializer()


class AdminStatisticsSerializer(serializers.Serializer):
    total_users = serializers.IntegerField()
    total_students = serializers.IntegerField()
    total_wallets = serializers.IntegerField()
    total_transactions = serializers.IntegerField()
    total_anomaly_transactions = serializers.IntegerField()
    total_system_balance = serializers.FloatField()


class AdminUsersDataSerializer(serializers.Serializer):
    system_statistics = AdminStatisticsSerializer()
    users = UserProfileSerializer(many=True)


class AdminUsersResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField(default=True)
    data = AdminUsersDataSerializer()
