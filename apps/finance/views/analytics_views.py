"""
Module 5 (analytics_engine): Burn-Rate Forecaster, Anomaly Detector,
RiskClassifier (Financial Health Score), Spending Structure, and Report Export (CSV/Excel).
"""
from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.finance.engines import (
    CSVReportExporter,
    ExcelReportExporter,
)
from apps.finance.repositories import (
    TransactionRepository,
    WalletRepository,
)
from apps.finance.serializers import (
    AnomalyReportResponseSerializer,
    BurnRateQuerySerializer,
    BurnRateResponseSerializer,
    FinancialHealthResponseSerializer,
)
from apps.finance.services import AnalyticsService
from core.permissions import IsStudentOwner
from core.responses import APIResponse


class BurnRateForecastAPIView(APIView):
    """
    API 27 (Module Ăn Điểm 1): Dự báo tốc độ tiêu tiền & ngày cạn ví (`BurnRateForecaster`).
    Tầng View chỉ validate query bằng Serializer và ủy quyền toàn bộ cho `AnalyticsService`.
    """

    permission_classes = [IsStudentOwner]

    @extend_schema(
        parameters=[BurnRateQuerySerializer],
        responses={200: BurnRateResponseSerializer},
        tags=["5. Analytics & ML Serving Engine"],
        summary="Dự báo tốc độ tiêu tiền biến đổi & Ngày cạn ví (BurnRateForecaster)",
    )
    def get(self, request):
        query = BurnRateQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        result = AnalyticsService().forecast_burn_rate(
            user_id=request.user.id,
            **query.validated_data,
        )
        return APIResponse.success(
            data=result.to_dict(),
            message="Dự báo burn-rate thành công.",
        )


class AnomalyDetectionAPIView(APIView):
    """
    API 28 (Module Ăn Điểm 2): Quét & Phát hiện giao dịch bất thường (`SpendingAnomalyDetector`).
    Hỗ trợ GET (chỉ đọc) và POST (quét + ghi `is_anomaly` và `BudgetAlertLog` idempotent qua Service).
    """

    permission_classes = [IsStudentOwner]

    @extend_schema(
        responses={200: AnomalyReportResponseSerializer},
        tags=["5. Analytics & ML Serving Engine"],
        summary="Xem báo cáo các giao dịch chi tiêu bất thường (Robust Z-Score + IQR theo danh mục)",
    )
    def get(self, request):
        result = AnalyticsService().detect_anomalies(user_id=request.user.id)
        return APIResponse.success(
            data=result.to_dict(),
            message="Phát hiện bất thường thành công.",
        )

    @extend_schema(
        request=None,
        responses={200: AnomalyReportResponseSerializer},
        tags=["5. Analytics & ML Serving Engine"],
        summary="Quét giao dịch bất thường & tự động gắn cờ is_anomaly vào CSDL (idempotent)",
    )
    def post(self, request):
        result, newly_flagged = AnalyticsService().scan_anomalies(user_id=request.user.id)
        payload = result.to_dict()
        payload["newly_flagged"] = newly_flagged
        return APIResponse.success(
            data=payload,
            message="Quét giao dịch bất thường hoàn tất.",
        )


class FinancialHealthScoreAPIView(APIView):
    """
    API 29 (Module Ăn Điểm 3): Chấm điểm Sức khỏe Tài chính (0–100) theo tháng (`FinancialHealthScorer`)
    + khuyến nghị từ `SavingStrategy` (Strategy Pattern).
    """

    permission_classes = [IsStudentOwner]

    @extend_schema(
        responses={200: FinancialHealthResponseSerializer},
        tags=["5. Analytics & ML Serving Engine"],
        summary="Chấm điểm Sức khỏe Tài chính (0-100) & Khuyến nghị SavingStrategy",
    )
    def get(self, request):
        result = AnalyticsService().financial_health(user_id=request.user.id)
        return APIResponse.success(
            data=result.to_dict(),
            message="Chấm điểm sức khỏe tài chính thành công.",
        )


class SpendingStructureAPIView(APIView):
    """
    API 30: Thống kê tỷ trọng chi tiêu Thiết yếu (Essential) vs Không thiết yếu (Non-essential).
    (Sẽ tách riêng thành `AnalyticsService.spending_structure` với groupby/pivot_table tuần ở Pha 4).
    """

    permission_classes = [IsStudentOwner]

    @extend_schema(
        responses={200: OpenApiTypes.OBJECT},
        tags=["5. Analytics & ML Serving Engine"],
        summary="Thống kê tỷ trọng chi tiêu Essential vs Non-essential",
    )
    def get(self, request):
        result = AnalyticsService().financial_health(user_id=request.user.id)
        return APIResponse.success(
            data=result.to_dict()["spending_structure"],
            message="Thống kê cơ cấu chi tiêu thành công.",
        )


class ReportExportAPIView(APIView):
    """
    API 31: Xuất báo cáo tổng hợp chi tiêu tháng ra file `.csv` hoặc `.xlsx`
    áp dụng Strategy Pattern (`CSVReportExporter` / `ExcelReportExporter`).
    """

    permission_classes = [IsStudentOwner]
    transaction_repo = TransactionRepository()
    wallet_repo = WalletRepository()

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="export_format",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Định dạng xuất báo cáo: `csv` (mặc định) hoặc `xlsx`",
            )
        ],
        responses={200: OpenApiTypes.BINARY},
        tags=["5. Analytics & ML Serving Engine"],
        summary="Xuất báo cáo chi tiêu ra file CSV hoặc Excel (Strategy Pattern)",
    )
    def get(self, request):
        export_format = request.query_params.get("export_format", "csv").lower()
        user_id = request.user.id
        expense_records = self.transaction_repo.get_expense_records_for_analytics(
            user_id=user_id
        )
        total_balance = self.wallet_repo.get_total_balance(user_id=user_id)

        exporter_cls = (
            ExcelReportExporter if export_format in ("xlsx", "excel") else CSVReportExporter
        )
        exporter = exporter_cls(
            transactions=expense_records,
            summary={"current_balance": float(total_balance)},
        )
        file_bytes = exporter.generate()

        filename = f"uit_student_expense_report.{exporter.file_extension}"
        response = HttpResponse(file_bytes, content_type=exporter.content_type)
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
