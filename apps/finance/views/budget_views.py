"""
Module 4 (budget_alert): MonthlyBudget (CRUD + Clone Previous Month),
RecurringBill CRUD, and BudgetAlertLog APIViews.
"""
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import ValidationError
from apps.finance.models import RecurringBill
from apps.finance.serializers import (
    BudgetAlertLogSerializer,
    MonthlyBudgetSerializer,
    RecurringBillSerializer,
)
from apps.finance.serializers.budget_serializers import (
    BudgetAlertLogListResponseSerializer,
    BudgetAlertLogResponseSerializer,
    BudgetPeriodSerializer,
    MonthlyBudgetListResponseSerializer,
    MonthlyBudgetResponseSerializer,
    MonthlyBudgetUpdateSerializer,
)
from apps.finance.services import BudgetAlertService, BudgetService
from core.exceptions import ResourceNotFoundException
from core.openapi_contract import APIErrorSerializer
from core.permissions import IsStudentOwner


class BudgetListCreateAPIView(APIView):
    """API 22 & 23: Xem danh sách ngân sách tháng và thiết lập hạn mức ngân sách."""

    permission_classes = [IsStudentOwner]
    budget_service = BudgetService()

    @extend_schema(
        parameters=[
            OpenApiParameter("month", int, description="Tháng (1-12)"),
            OpenApiParameter("year", int, description="Năm (2020-2100)"),
            OpenApiParameter("category", OpenApiTypes.UUID, description="UUID danh mục chi"),
        ],
        responses={200: MonthlyBudgetListResponseSerializer},
        tags=["4. Budgets & Alerts"],
        summary="Danh sách hạn mức & tiến độ sử dụng ngân sách tháng",
    )
    def get(self, request):
        period = BudgetPeriodSerializer(data=request.query_params)
        period.is_valid(raise_exception=True)
        budgets = self.budget_service.list_user_budgets(
            user_id=request.user.id,
            month=period.validated_data.get("month"),
            year=period.validated_data.get("year"),
            category_id=period.validated_data.get("category"),
        )
        serializer = MonthlyBudgetSerializer(budgets, many=True)
        return Response({"success": True, "data": serializer.data})

    @extend_schema(
        request=MonthlyBudgetSerializer,
        responses={201: MonthlyBudgetResponseSerializer, 400: OpenApiTypes.OBJECT},
        tags=["4. Budgets & Alerts"],
        summary="Tạo ngân sách tháng (báo lỗi nếu trùng)",
        examples=[OpenApiExample("Tạo ngân sách danh mục", value={
            "category": "00000000-0000-0000-0000-000000000001",
            "month": 6, "year": 2026, "allocated_amount": "500000.00",
            "alert_threshold_pct": 80,
        }, request_only=True), OpenApiExample("Tạo ngân sách thành công", value={
            "success": True, "data": {
                "id": "00000000-0000-0000-0000-000000000002",
                "category": "00000000-0000-0000-0000-000000000001",
                "category_name": "Ăn uống", "month": 6, "year": 2026,
                "allocated_amount": "500000.00", "spent_amount": "0.00",
                "remaining_amount": "500000.00", "alert_threshold_pct": 80,
                "usage_percentage": 0.0,
            },
        }, response_only=True, status_codes=["201"])],
    )
    def post(self, request):
        serializer = MonthlyBudgetSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        budget = self.budget_service.create_budget(
            user_id=request.user.id, validated_data=serializer.validated_data
        )
        return Response(
            {"success": True, "data": MonthlyBudgetSerializer(budget).data},
            status=status.HTTP_201_CREATED,
        )


class BudgetDetailAPIView(APIView):
    """API 24: Điều chỉnh hạn mức hoặc xóa mềm ngân sách tháng."""

    permission_classes = [IsStudentOwner]
    budget_service = BudgetService()

    @extend_schema(
        request=MonthlyBudgetUpdateSerializer,
        responses={200: MonthlyBudgetResponseSerializer},
        tags=["4. Budgets & Alerts"],
        summary="Điều chỉnh hạn mức ngân sách tháng",
    )
    def put(self, request, budget_id):
        serializer = MonthlyBudgetUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if set(request.data) - set(serializer.fields):
            raise ValidationError("Chỉ được cập nhật allocated_amount và alert_threshold_pct.")
        budget = self.budget_service.update_budget_by_id(
            user_id=request.user.id,
            budget_id=budget_id,
            validated_data=serializer.validated_data,
        )
        return Response({"success": True, "data": MonthlyBudgetSerializer(budget).data})

    @extend_schema(
        responses={200: OpenApiTypes.OBJECT},
        tags=["4. Budgets & Alerts"],
        summary="Xóa mềm hạn mức ngân sách tháng",
    )
    def delete(self, request, budget_id):
        self.budget_service.delete_budget_by_id(
            user_id=request.user.id, budget_id=budget_id
        )
        return Response({"success": True, "message": "Đã xóa ngân sách thành công."})


class BudgetClonePreviousMonthAPIView(APIView):
    """API 25: Sao chép cấu hình hạn mức ngân sách tháng trước sang tháng hiện tại."""

    permission_classes = [IsStudentOwner]
    budget_service = BudgetService()

    @extend_schema(
        request=BudgetPeriodSerializer,
        responses={201: MonthlyBudgetListResponseSerializer, 400: OpenApiTypes.OBJECT},
        tags=["4. Budgets & Alerts"],
        summary="Sao chép hạn mức ngân sách tháng trước sang tháng mới",
        examples=[OpenApiExample("Sao chép sang tháng 1", value={"month": 1, "year": 2026}, request_only=True)],
    )
    def post(self, request):
        period = BudgetPeriodSerializer(data=request.data)
        period.is_valid(raise_exception=True)
        cloned = self.budget_service.clone_previous_month_budgets(
            user_id=request.user.id,
            target_month=period.validated_data.get("month"),
            target_year=period.validated_data.get("year"),
        )
        return Response(
            {"success": True, "data": MonthlyBudgetSerializer(cloned, many=True).data},
            status=status.HTTP_201_CREATED,
        )


class BudgetAlertListAPIView(APIView):
    """API 26: Danh sách cảnh báo vượt 80%, 100%, Anomaly và Burn-rate."""

    permission_classes = [IsStudentOwner]
    alert_service = BudgetAlertService()

    @extend_schema(
        responses={200: BudgetAlertLogListResponseSerializer, 401: APIErrorSerializer},
        tags=["4. Budgets & Alerts"],
        summary="Lấy danh sách cảnh báo tài chính của sinh viên",
        description=(
            "Chỉ trả về log của người dùng đã đăng nhập, gồm ngân sách, bất thường và dự báo. "
            "Cảnh báo ngân sách được ghi khi mức sử dụng đi từ dưới ngưỡng lên ít nhất ngưỡng "
            "cấu hình (mặc định 80%) hoặc 100%, kể cả khi hạ ngưỡng xuống dưới mức sử dụng "
            "hiện tại; mức sử dụng tiếp tục ở trên ngưỡng không ghi lặp."
        ),
    )
    def get(self, request):
        alerts = self.alert_service.list_user_alerts(user_id=request.user.id)
        serializer = BudgetAlertLogSerializer(alerts, many=True)
        return Response({"success": True, "data": serializer.data})


class BudgetAlertMarkReadAPIView(APIView):
    """Đánh dấu đã đọc một cảnh báo ngân sách."""

    permission_classes = [IsStudentOwner]
    alert_service = BudgetAlertService()

    @extend_schema(
        request=None,
        responses={200: BudgetAlertLogResponseSerializer, 401: APIErrorSerializer, 404: APIErrorSerializer},
        tags=["4. Budgets & Alerts"],
        summary="Đánh dấu đã đọc cảnh báo tài chính",
        description="Chỉ chủ sở hữu log được đánh dấu đã đọc; gọi lại không tạo thêm log.",
    )
    def patch(self, request, alert_id):
        alert = self.alert_service.mark_alert_as_read(
            user_id=request.user.id, alert_id=alert_id
        )
        return Response(
            {"success": True, "data": BudgetAlertLogSerializer(alert).data}
        )


class RecurringBillListCreateAPIView(APIView):
    """API 19 & 20: Quản lý các khoản hóa đơn định kỳ KTX (Tiền phòng KTX, 4G, điện nước)."""

    permission_classes = [IsStudentOwner]
    budget_service = BudgetService()

    @extend_schema(
        responses={200: RecurringBillSerializer(many=True)},
        tags=["3. Categories, Transactions & Recurring Bills"],
        summary="Danh sách hóa đơn định kỳ (KTX, 4G, Điện nước)",
    )
    def get(self, request):
        bills = self.budget_service.budget_repo.get_active_recurring_bills(
            user_id=request.user.id
        )
        return Response(
            {"success": True, "data": RecurringBillSerializer(bills, many=True).data}
        )

    @extend_schema(
        request=RecurringBillSerializer,
        responses={201: RecurringBillSerializer},
        tags=["3. Categories, Transactions & Recurring Bills"],
        summary="Thêm hóa đơn định kỳ mới",
    )
    def post(self, request):
        serializer = RecurringBillSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        bill = serializer.save(user=request.user)
        return Response(
            {"success": True, "data": RecurringBillSerializer(bill).data},
            status=status.HTTP_201_CREATED,
        )


class RecurringBillDetailAPIView(APIView):
    """Cập nhật hoặc xóa mềm hóa đơn định kỳ KTX."""

    permission_classes = [IsStudentOwner]

    @extend_schema(
        request=RecurringBillSerializer,
        responses={200: RecurringBillSerializer},
        tags=["3. Categories, Transactions & Recurring Bills"],
        summary="Cập nhật hóa đơn định kỳ KTX",
    )
    def put(self, request, bill_id):
        bill = RecurringBill.objects.filter(
            id=bill_id, user=request.user, is_deleted=False
        ).first()
        if not bill:
            raise ResourceNotFoundException(
                f"Không tìm thấy hóa đơn định kỳ với ID={bill_id}."
            )
        serializer = RecurringBillSerializer(
            bill, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"success": True, "data": serializer.data})

    @extend_schema(
        responses={200: OpenApiTypes.OBJECT},
        tags=["3. Categories, Transactions & Recurring Bills"],
        summary="Xóa mềm hóa đơn định kỳ KTX",
    )
    def delete(self, request, bill_id):
        bill = RecurringBill.objects.filter(
            id=bill_id, user=request.user, is_deleted=False
        ).first()
        if not bill:
            raise ResourceNotFoundException(
                f"Không tìm thấy hóa đơn định kỳ với ID={bill_id}."
            )
        bill.soft_delete()
        return Response({"success": True, "message": "Đã xóa hóa đơn định kỳ."})
