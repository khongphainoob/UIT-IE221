"""Hybrid MVT Presentation Layer (`web_views.py`):
Renders `templates/finance/dashboard.html` for Student Expense Burn-Rate, Anomaly Detection & Financial Health Analytics.
"""
from datetime import date

from django.views.generic import TemplateView
from rest_framework.exceptions import ValidationError

from apps.finance.models import UserAccount
from apps.finance.repositories import WalletRepository
from apps.finance.serializers.analytics_serializers import validate_analysis_year
from apps.finance.services import AnalyticsService


class StudentDashboardTemplateView(TemplateView):
    """[V - VIEW / T - TEMPLATE HTML] Render trang Web Dashboard cho sinh viên.

    Hỗ trợ chọn sinh viên qua query `?student=24520001` (mặc định ưu tiên
    `24520001@gm.uit.edu.vn`) và tùy chọn `?reference_date=YYYY-MM-DD` để tái lập demo.
    """

    template_name = "finance/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        requested_code = self.request.GET.get("student", "").strip()
        ref_raw = self.request.GET.get("reference_date", "").strip()
        ref_date: date | None = None
        if ref_raw:
            try:
                ref_date = date.fromisoformat(ref_raw)
                validate_analysis_year(ref_date)
            except (ValueError, ValidationError):
                ref_date = None

        student = None
        if requested_code:
            student = (
                UserAccount.objects.filter(student_code=requested_code).first()
                or UserAccount.objects.filter(email=requested_code).first()
            )
        if not student:
            student = (
                UserAccount.objects.filter(email="24520001@gm.uit.edu.vn").first()
                or UserAccount.objects.filter(role=UserAccount.Role.STUDENT)
                .order_by("email")
                .first()
                or UserAccount.objects.order_by("email").first()
            )
        if not student:
            context["has_data"] = False
            return context

        wallet_repo = WalletRepository()
        analytics_service = AnalyticsService(wallet_repo=wallet_repo)

        burn_report = analytics_service.forecast_burn_rate(
            user_id=student.id, reference_date=ref_date
        ).to_dict()
        anomaly_report = analytics_service.detect_anomalies(
            user_id=student.id, reference_date=ref_date
        ).to_dict()
        health_report = analytics_service.financial_health(
            user_id=student.id, reference_date=ref_date
        ).to_dict()
        structure_report = analytics_service.spending_structure(
            user_id=student.id, reference_date=ref_date
        )

        context.update(
            {
                "has_data": True,
                "student": student,
                "wallets": wallet_repo.get_user_wallets(user_id=student.id),
                "burn_report": burn_report,
                "anomaly_report": anomaly_report,
                "health_report": health_report,
                "structure_report": structure_report,
            }
        )
        return context
