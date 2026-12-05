"""Module 5 (`analytics_engine`) — Tầng View mỏng cho 6 REST API phân tích tài chính.

Quy chuẩn kiến trúc:
- Tầng View tuyệt đối KHÔNG truy vấn ORM (`Model.objects`), KHÔNG gọi thẳng Repository
  hay Exporter; mọi xử lý đi qua `AnalyticsService`.
- Bảo mật IDOR (CS13): `user_id` CHỈ lấy từ `request.user.id` (JWT token); tham số
  `?user_id=...` do client gửi thêm bị bỏ qua hoàn toàn.
- 6 route chuẩn + 3 route alias cũ được giữ với `deprecated=True` trên Swagger để
  tương thích ngược.
"""
from __future__ import annotations

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework.views import APIView

from apps.finance.serializers import (
    AnomalyReportResponseSerializer,
    AnomalyScanRequestSerializer,
    AnomalyScanResponseSerializer,
    BurnRateQuerySerializer,
    BurnRateResponseSerializer,
    DateRangeQuerySerializer,
    ErrorEnvelopeSerializer,
    ExportReportQuerySerializer,
    FinancialHealthQuerySerializer,
    FinancialHealthResponseSerializer,
    MLRiskQuerySerializer,
    MLRiskResponseSerializer,
    SpendingStructureResponseSerializer,
    envelope,
)
from apps.finance.services import AnalyticsService
from core.permissions import IsStudentOwner
from core.responses import APIResponse

# =============================================================================
# OpenApiExample thật (SV 24520001, seed=221, reference_date=2026-11-23)
# =============================================================================

_EXAMPLE_BURN_RATE = {
    "success": True,
    "status": "success",
    "message": "Dự báo burn-rate thành công.",
    "data": {
        "status": "OK",
        "meta": {
            "engine": "burn_rate_forecaster",
            "version": "2.0.0",
            "method": "huber_daily_trend",
            "params": {
                "lookback_days": 30,
                "min_days_observed": 7,
                "min_active_days": 3,
                "huber_min_days": 14,
                "ewm_span": 7,
                "max_forecast_horizon_days": 365,
                "safety_buffer": 0,
                "n_fixed_categories": 3,
            },
            "reference_date": "2026-11-23",
            "window_start": "2026-10-25",
            "window_end": "2026-11-23",
            "n_input_rows": 99,
            "warnings": [],
        },
        "current_balance": 4000000,
        "pending_fixed_bills": 0,
        "available_balance": 4000000,
        "days_observed": 30,
        "active_spending_days": 28,
        "daily_burn_rate": 104829,
        "fixed_costs_in_window": 1899000,
        "method_comparison": {
            "mean_baseline": 235233,
            "ewm_baseline": 114718,
            "huber_daily_trend": 104829,
            "linear_daily_trend": 98140,
        },
        "days_until_exhaustion": 38,
        "predicted_exhaustion_date": "2026-12-31",
        "remaining_days_in_month": 8,
        "recommended_daily_limit": 500000,
        "is_burn_rate_critical": False,
        "daily_trend": [
            {"date": "2026-11-22", "daily_variable": 43000, "ewm_7": 121624},
            {"date": "2026-11-23", "daily_variable": 94000, "ewm_7": 114718},
        ],
        "assumptions": [
            "Chuỗi ngày tính theo múi giờ Việt Nam, đã tách 1,899,000đ chi cố định và trừ 0đ hóa đơn đang chờ vào số dư khả dụng.",
            "Phương pháp 'huber_daily_trend' đo tốc độ chi sinh hoạt điển hình trên 30 ngày quan sát (khoản mua lớn đột biến do bộ phát hiện bất thường cảnh báo riêng).",
        ],
    },
}

_EXAMPLE_ANOMALIES = {
    "success": True,
    "status": "success",
    "message": "Phát hiện bất thường thành công.",
    "data": {
        "status": "OK",
        "meta": {
            "engine": "spending_anomaly_detector",
            "version": "2.0.0",
            "method": "robust_z+iqr",
            "params": {
                "z_threshold": 3.5,
                "iqr_k": 1.5,
                "min_amount": 100000,
                "min_group_size": 8,
                "min_user_fallback_size": 20,
                "median_multiple": 3.0,
                "modified_z_scale": 0.6745,
                "n_fixed_categories": 3,
            },
            "reference_date": "2026-11-23",
            "window_start": "2026-09-28",
            "window_end": "2026-11-23",
            "n_input_rows": 146,
            "warnings": [],
        },
        "total_analyzed": 146,
        "anomaly_count": 3,
        "groups": [
            {
                "category": "Giao lưu, CLB & Sự kiện UIT",
                "n": 15,
                "median": 76000,
                "mad": 16000,
                "q1": 59000,
                "q3": 89000,
                "upper_fence": 134000,
                "comparison_group": "category",
            },
            {
                "category": "Giải trí & Trà sữa",
                "n": 29,
                "median": 49000,
                "mad": 12000,
                "q1": 40000,
                "q3": 66000,
                "upper_fence": 105000,
                "comparison_group": "category",
            },
        ],
        "anomalies": [
            {
                "id": "74810038-d47f-4b4a-9c68-31e214bd2379",
                "amount": 1280000,
                "category": "Giao lưu, CLB & Sự kiện UIT",
                "transaction_date": "2026-10-11T02:35:00+07:00",
                "robust_z": 50.76,
                "anomaly_score": 50.76,
                "upper_fence": 134000,
                "comparison_group": "category",
                "reason": "Khoản 1,280,000đ gấp 16.8 lần trung vị danh mục 'Giao lưu, CLB & Sự kiện UIT' (76,000đ), vượt ngưỡng IQR 134,000đ (M=50.8 >= 3.5).",
            }
        ],
    },
}

_EXAMPLE_ANOMALY_SCAN = {
    "success": True,
    "status": "success",
    "message": "Quét giao dịch bất thường hoàn tất.",
    "data": {
        **_EXAMPLE_ANOMALIES["data"],
        "newly_flagged": ["74810038-d47f-4b4a-9c68-31e214bd2379"],
    },
}

_EXAMPLE_HEALTH = {
    "success": True,
    "status": "success",
    "message": "Chấm điểm sức khỏe tài chính thành công.",
    "data": {
        "status": "OK",
        "meta": {
            "engine": "financial_health_scorer",
            "version": "2.0.0",
            "method": "weighted_health_score",
            "params": {
                "weights": {
                    "budget_pace": 0.3,
                    "runway": 0.3,
                    "essential_mix": 0.2,
                    "anomaly_rate": 0.1,
                    "cashflow": 0.1,
                },
                "safe_min_score": 75,
                "warning_min_score": 50,
            },
            "reference_date": "2026-11-23",
            "window_start": "2026-11-01",
            "window_end": "2026-11-23",
            "n_input_rows": 75,
            "warnings": [],
        },
        "financial_health_score": 57,
        "risk_level": "WARNING",
        "components": [
            {
                "name": "budget_pace",
                "raw_value": 1.7997,
                "score": 20.03,
                "weight": 0.3,
                "weighted_contribution": 6.01,
                "description": "Tiến độ chi MTD 6,209,000đ so với mức phân bổ ngày 23/30 (pace=1.80).",
            },
            {
                "name": "runway",
                "raw_value": 4.75,
                "score": 100.0,
                "weight": 0.3,
                "weighted_contribution": 30.0,
                "description": "Ví dự kiến trụ được 38 ngày / 8 ngày còn lại trong tháng.",
            },
            {
                "name": "essential_mix",
                "raw_value": 0.4463,
                "score": 63.43,
                "weight": 0.2,
                "weighted_contribution": 12.69,
                "description": "Tỷ trọng chi không thiết yếu tháng này đạt 44.6%.",
            },
            {
                "name": "anomaly_rate",
                "raw_value": 0.0133,
                "score": 86.67,
                "weight": 0.1,
                "weighted_contribution": 8.67,
                "description": "Tỷ lệ giao dịch bất thường trong tháng là 1.3% (1/75 giao dịch).",
            },
            {
                "name": "cashflow",
                "raw_value": -4.1742,
                "score": 0.0,
                "weight": 0.1,
                "weighted_contribution": 0.0,
                "description": "Tỷ lệ giữ lại dòng tiền tháng này đạt -417.4% (thu 1,200,000đ vs chi 6,209,000đ).",
            },
        ],
        "spending_structure": {
            "total_spent": 6209000,
            "essential_spent": 3438000,
            "non_essential_spent": 2771000,
            "essential_percentage": 55.37,
            "non_essential_percentage": 44.63,
        },
        "saving_recommendation": {
            "strategy_mode": "EMERGENCY_SURVIVAL",
            "title": "Chế độ Tiết kiệm Khẩn cấp Cuối tháng (Siết chi không thiết yếu)",
            "recommended_daily_cap": 375000,
            "action_items": [
                "Giới hạn chi ăn uống thiết yếu tối đa 375,000 VNĐ/ngày (bằng 75% hạn mức chuẩn).",
                "Tạm dừng chi tiêu Giải trí/Trà sữa (đang chiếm 44.6% tổng chi tháng).",
                "Ưu tiên đi xe buýt/Metro thay cho xe công nghệ để bảo toàn số dư ví tới cuối tháng.",
            ],
        },
    },
}

_EXAMPLE_SPENDING_STRUCTURE = {
    "success": True,
    "status": "success",
    "message": "Thống kê cơ cấu chi tiêu thành công.",
    "data": {
        "status": "OK",
        "meta": {
            "engine": "spending_structure",
            "version": "2.0.0",
            "method": "pandas_groupby_pivot",
            "params": {"default_window_days": 30},
            "reference_date": "2026-11-23",
            "window_start": "2026-10-25",
            "window_end": "2026-11-23",
            "n_input_rows": 99,
            "warnings": [],
        },
        "summary": {
            "total_spent": 8956000,
            "essential_spent": 5643000,
            "non_essential_spent": 3313000,
            "essential_percentage": 63.0,
            "non_essential_percentage": 37.0,
            "transaction_count": 99,
        },
        "by_category": [
            {
                "category": "Học phí & Giáo trình",
                "is_essential": True,
                "transaction_count": 16,
                "amount": 2257000,
                "percentage": 25.2,
            },
            {
                "category": "Mua sắm & Phụ kiện Công nghệ",
                "is_essential": False,
                "transaction_count": 6,
                "amount": 2047000,
                "percentage": 22.9,
            },
        ],
        "by_week": [
            {
                "week_start": "2026-10-19",
                "essential": 1632000,
                "non_essential": 0,
                "total": 1632000,
            },
            {
                "week_start": "2026-11-02",
                "essential": 967000,
                "non_essential": 1968000,
                "total": 2935000,
            },
        ],
    },
}


# =============================================================================
# 6 API Chuẩn của Module 5
# =============================================================================


class BurnRateForecastAPIView(APIView):
    """API 27: Dự báo tốc độ chi tiêu biến đổi & ngày cạn ví (`BurnRateForecaster`)."""

    permission_classes = [IsStudentOwner]

    @extend_schema(
        parameters=[BurnRateQuerySerializer],
        responses={
            200: envelope(BurnRateResponseSerializer),
            400: ErrorEnvelopeSerializer,
            401: ErrorEnvelopeSerializer,
        },
        tags=["5. Analytics & ML Serving Engine"],
        summary="Dự báo tốc độ tiêu tiền biến đổi & Ngày cạn ví (BurnRateForecaster)",
        description=(
            "Phương pháp: Tách khoản cố định từ RecurringBill, lấp đầy ngày 0đ theo giờ VN "
            "rồi ước lượng bằng hồi quy Huber trên chuỗi chi biến đổi theo ngày (mặc định khi đủ 14 ngày). "
            "Giới hạn: Không tự dự báo khoản chi bất thường hay học phí mùa vụ chưa khai báo."
        ),
        examples=[
            OpenApiExample(
                "SV 24520001 tại 2026-11-23",
                value=_EXAMPLE_BURN_RATE,
                response_only=True,
                status_codes=["200"],
            )
        ],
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
    """API 28: Phát hiện giao dịch bất thường chỉ đọc (`GET /api/v1/analytics/anomalies/`)."""

    permission_classes = [IsStudentOwner]

    @extend_schema(
        parameters=[DateRangeQuerySerializer],
        responses={
            200: envelope(AnomalyReportResponseSerializer),
            400: ErrorEnvelopeSerializer,
            401: ErrorEnvelopeSerializer,
        },
        tags=["5. Analytics & ML Serving Engine"],
        summary="Xem báo cáo giao dịch bất thường theo danh mục (chỉ đọc)",
        description=(
            "Phương pháp: Kết hợp Modified Z-Score (ngưỡng 3.5) và hàng rào trên IQR (Q3 + 1.5·IQR) "
            "trên từng danh mục chi biến đổi có ít nhất 8 mẫu (dự phòng theo user >= 20 mẫu). "
            "Giới hạn: Endpoint chỉ đọc, không ghi cờ vào DB và bỏ qua khoản dưới 100,000đ."
        ),
        examples=[
            OpenApiExample(
                "SV 24520001 tại 2026-11-23",
                value=_EXAMPLE_ANOMALIES,
                response_only=True,
                status_codes=["200"],
            )
        ],
    )
    def get(self, request):
        query = DateRangeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        result = AnalyticsService().detect_anomalies(
            user_id=request.user.id,
            **query.validated_data,
        )
        return APIResponse.success(
            data=result.to_dict(),
            message="Phát hiện bất thường thành công.",
        )


class AnomalyScanAPIView(APIView):
    """API 29: Quét giao dịch bất thường & ghi cờ/alert idempotent (`POST /analytics/anomalies/scan/`)."""

    permission_classes = [IsStudentOwner]

    @extend_schema(
        request=AnomalyScanRequestSerializer,
        responses={
            200: envelope(AnomalyScanResponseSerializer),
            400: ErrorEnvelopeSerializer,
            401: ErrorEnvelopeSerializer,
        },
        tags=["5. Analytics & ML Serving Engine"],
        summary="Quét giao dịch bất thường & gắn cờ is_anomaly + alert (idempotent)",
        description=(
            "Phương pháp: Chạy SpendingAnomalyDetector rồi cập nhật hàng loạt cờ is_anomaly "
            "và tạo BudgetAlertLog cho các giao dịch mới phát hiện trong một @transaction.atomic. "
            "Giới hạn: Bấm quét nhiều lần không tạo cảnh báo trùng nhờ kiểm tra theo transaction_id."
        ),
        examples=[
            OpenApiExample(
                "Quét lần đầu SV 24520001",
                value=_EXAMPLE_ANOMALY_SCAN,
                response_only=True,
                status_codes=["200"],
            )
        ],
    )
    def post(self, request):
        raw_input = request.data if request.data else request.query_params
        serializer = AnomalyScanRequestSerializer(data=raw_input)
        serializer.is_valid(raise_exception=True)
        result, newly_flagged = AnalyticsService().scan_anomalies(
            user_id=request.user.id,
            **serializer.validated_data,
        )
        payload = result.to_dict()
        payload["newly_flagged"] = newly_flagged
        return APIResponse.success(
            data=payload,
            message="Quét giao dịch bất thường hoàn tất.",
        )


class FinancialHealthScoreAPIView(APIView):
    """API 30: Chấm điểm Sức khỏe Tài chính (0–100) theo tháng & Khuyến nghị SavingStrategy."""

    permission_classes = [IsStudentOwner]

    @extend_schema(
        parameters=[FinancialHealthQuerySerializer],
        responses={
            200: envelope(FinancialHealthResponseSerializer),
            400: ErrorEnvelopeSerializer,
            401: ErrorEnvelopeSerializer,
        },
        tags=["5. Analytics & ML Serving Engine"],
        summary="Chấm điểm Sức khỏe Tài chính (0-100) & Khuyến nghị SavingStrategy",
        description=(
            "Phương pháp: Tổng hợp 5 thành phần theo tháng (tiến độ ngân sách 30%, sức trụ ví 30%, "
            "tỷ trọng thiết yếu 20%, tỷ lệ bất thường 10%, dòng tiền 10%), tự chuẩn hóa lại trọng số khi thiếu dữ liệu. "
            "Giới hạn: Trọng số là quy tắc chuyên gia minh bạch, không phải mô hình hộp đen."
        ),
        examples=[
            OpenApiExample(
                "SV 24520001 tháng 11/2026 tại 2026-11-23",
                value=_EXAMPLE_HEALTH,
                response_only=True,
                status_codes=["200"],
            )
        ],
    )
    def get(self, request):
        query = FinancialHealthQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        result = AnalyticsService().financial_health(
            user_id=request.user.id,
            **query.validated_data,
        )
        return APIResponse.success(
            data=result.to_dict(),
            message="Chấm điểm sức khỏe tài chính thành công.",
        )


class MLRiskAPIView(APIView):
    """API 32 (Pha 6): Dự đoán rủi ro tài chính bằng RandomForest học trên dữ liệu ngân hàng thật Berka."""

    permission_classes = [IsStudentOwner]

    @extend_schema(
        parameters=[MLRiskQuerySerializer],
        responses={
            200: envelope(MLRiskResponseSerializer),
            400: ErrorEnvelopeSerializer,
            401: ErrorEnvelopeSerializer,
            503: ErrorEnvelopeSerializer,
        },
        tags=["5. Analytics & ML Serving Engine"],
        summary="Dự đoán rủi ro tài chính bằng RandomForest (học trên dữ liệu ngân hàng thật Berka)",
        description=(
            "Phương pháp: Tính 9 đặc trưng tỷ lệ từ dòng tiền 60 ngày (số dư thấp nhất / thu nhập tháng, "
            "chi / thu, tỷ lệ ngày số dư thấp, độ biến động chi theo tuần...), đưa vào RandomForest đã huấn luyện "
            "offline trên 682 khoản vay thật của ngân hàng Séc (PKDD'99) và nạp 1 lần qua Singleton MLModelRegistry. "
            "Kiểm chứng chéo 5-fold x 10: ROC-AUC ~0,81 (LogisticRegression ~0,74, luật 1 ngưỡng ~0,67). "
            "Giới hạn: Khác miền dữ liệu (người vay Séc 1993-1998 vs sinh viên VN) nên chỉ là tín hiệu tham khảo; "
            "trả 503 nếu máy chủ chưa có artifact mô hình."
        ),
    )
    def get(self, request):
        query = MLRiskQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        result = AnalyticsService().ml_risk(
            user_id=request.user.id,
            **query.validated_data,
        )
        return APIResponse.success(
            data=result.to_dict(),
            message="Dự đoán rủi ro tài chính bằng mô hình học máy thành công.",
        )


class SpendingStructureAPIView(APIView):
    """API 31: Thống kê cơ cấu chi tiêu Thiết yếu vs Không thiết yếu (`groupby` + `pivot_table`)."""

    permission_classes = [IsStudentOwner]

    @extend_schema(
        parameters=[DateRangeQuerySerializer],
        responses={
            200: envelope(SpendingStructureResponseSerializer),
            400: ErrorEnvelopeSerializer,
            401: ErrorEnvelopeSerializer,
        },
        tags=["5. Analytics & ML Serving Engine"],
        summary="Thống kê cơ cấu chi tiêu Essential vs Non-essential (GroupBy & Pivot)",
        description=(
            "Phương pháp: Thống kê mô tả thuần túy bằng Pandas groupby theo danh mục và pivot_table "
            "theo tuần (không gọi bất kỳ mô hình ML nào). "
            "Giới hạn: Khoảng thời gian tối đa 366 ngày, mặc định 30 ngày gần nhất."
        ),
        examples=[
            OpenApiExample(
                "SV 24520001 30 ngày tới 2026-11-23",
                value=_EXAMPLE_SPENDING_STRUCTURE,
                response_only=True,
                status_codes=["200"],
            )
        ],
    )
    def get(self, request):
        query = DateRangeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = AnalyticsService().spending_structure(
            user_id=request.user.id,
            **query.validated_data,
        )
        return APIResponse.success(
            data=data,
            message="Thống kê cơ cấu chi tiêu thành công.",
        )


class ReportExportAPIView(APIView):
    """API 32: Xuất báo cáo tổng hợp chi tiêu ra file `.csv` hoặc `.xlsx` (Strategy Pattern)."""

    permission_classes = [IsStudentOwner]

    @extend_schema(
        parameters=[ExportReportQuerySerializer],
        responses={
            (200, "text/csv"): OpenApiTypes.BINARY,
            (
                200,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ): OpenApiTypes.BINARY,
            400: ErrorEnvelopeSerializer,
            401: ErrorEnvelopeSerializer,
        },
        tags=["5. Analytics & ML Serving Engine"],
        summary="Xuất báo cáo chi tiêu ra file CSV hoặc Excel (Strategy Pattern)",
        description=(
            "Phương pháp: Dùng Strategy Pattern (CSVReportExporter BOM UTF-8 hoặc ExcelReportExporter "
            "2 sheet GiaoDich/TongHop), chèn dấu nháy đơn trước ô công thức để chống CSV/Excel injection. "
            "Giới hạn: Khoảng thời gian lọc tối đa 366 ngày, mặc định 30 ngày gần nhất."
        ),
    )
    def get(self, request):
        query = ExportReportQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        payload = AnalyticsService().build_export(
            user_id=request.user.id,
            student_code=getattr(request.user, "student_code", None),
            **query.validated_data,
        )
        response = HttpResponse(payload.content, content_type=payload.content_type)
        response["Content-Disposition"] = payload.content_disposition
        return response


# =============================================================================
# Route Alias Cũ (giữ để tương thích ngược, đánh dấu deprecated=True trên Swagger)
# =============================================================================


class DeprecatedBurnRateForecastAPIView(BurnRateForecastAPIView):
    """Alias cũ cho `/api/v1/analytics/burn-rate/` (deprecated=True trên Swagger)."""

    @extend_schema(
        deprecated=True,
        parameters=[BurnRateQuerySerializer],
        responses={
            200: envelope(BurnRateResponseSerializer),
            400: ErrorEnvelopeSerializer,
            401: ErrorEnvelopeSerializer,
        },
        tags=["5. Analytics & ML Serving Engine"],
        summary="[Deprecated] Dùng GET /api/v1/analytics/burn-rate/ thay thế",
    )
    def get(self, request):
        return super().get(request)


class DeprecatedDetectAnomaliesAPIView(APIView):
    """Alias cũ hỗ trợ cả GET và POST cho `/analytics/detect-anomalies/` (deprecated=True)."""

    permission_classes = [IsStudentOwner]

    @extend_schema(
        deprecated=True,
        parameters=[DateRangeQuerySerializer],
        responses={
            200: envelope(AnomalyReportResponseSerializer),
            400: ErrorEnvelopeSerializer,
            401: ErrorEnvelopeSerializer,
        },
        tags=["5. Analytics & ML Serving Engine"],
        summary="[Deprecated] Dùng GET /api/v1/analytics/anomalies/ thay thế",
    )
    def get(self, request):
        query = DateRangeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        result = AnalyticsService().detect_anomalies(
            user_id=request.user.id,
            **query.validated_data,
        )
        return APIResponse.success(
            data=result.to_dict(),
            message="Phát hiện bất thường thành công.",
        )

    @extend_schema(
        deprecated=True,
        request=AnomalyScanRequestSerializer,
        responses={
            200: envelope(AnomalyScanResponseSerializer),
            400: ErrorEnvelopeSerializer,
            401: ErrorEnvelopeSerializer,
        },
        tags=["5. Analytics & ML Serving Engine"],
        summary="[Deprecated] Dùng POST /api/v1/analytics/anomalies/scan/ thay thế",
    )
    def post(self, request):
        raw_input = request.data if request.data else request.query_params
        serializer = AnomalyScanRequestSerializer(data=raw_input)
        serializer.is_valid(raise_exception=True)
        result, newly_flagged = AnalyticsService().scan_anomalies(
            user_id=request.user.id,
            **serializer.validated_data,
        )
        payload = result.to_dict()
        payload["newly_flagged"] = newly_flagged
        return APIResponse.success(
            data=payload,
            message="Quét giao dịch bất thường hoàn tất.",
        )
