"""Tests toàn diện cho 6 API Module 5, bảo mật IDOR, OpenAPI Schema & Export (W4.04)."""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.finance.engines.contracts import VN_TZ
from apps.finance.models import (
    ExpenseCategory,
    ExpenseTransaction,
    UserAccount,
    Wallet,
)
from apps.finance.services import AnalyticsService


@pytest.mark.django_db
class TestAnalyticsRestAPIs:
    def test_api_matches_service_output(self, auth_client, student_user, historical_transactions):
        """plan §7.6: Kết quả JSON trả từ API phải khớp tuyệt đối output của `AnalyticsService`."""
        ref = date(2026, 11, 20)
        svc = AnalyticsService()

        res_burn = auth_client.get(
            reverse("analytics-burn-rate"),
            {"reference_date": ref.isoformat(), "lookback_days": 30},
        )
        assert res_burn.status_code == status.HTTP_200_OK
        assert res_burn.data["data"] == svc.forecast_burn_rate(
            user_id=student_user.id, reference_date=ref, lookback_days=30
        ).to_dict()

        res_anom = auth_client.get(
            reverse("analytics-anomalies"),
            {"reference_date": ref.isoformat()},
        )
        assert res_anom.status_code == status.HTTP_200_OK
        assert res_anom.data["data"] == svc.detect_anomalies(
            user_id=student_user.id, reference_date=ref
        ).to_dict()

        res_health = auth_client.get(
            reverse("analytics-financial-health"),
            {"reference_date": ref.isoformat()},
        )
        assert res_health.status_code == status.HTTP_200_OK
        assert res_health.data["data"] == svc.financial_health(
            user_id=student_user.id, reference_date=ref
        ).to_dict()

        res_struct = auth_client.get(
            reverse("analytics-spending-structure"),
            {"start_date": "2026-11-01", "end_date": "2026-11-30"},
        )
        assert res_struct.status_code == status.HTTP_200_OK
        assert res_struct.data["data"] == svc.spending_structure(
            user_id=student_user.id,
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 30),
        )

    def test_date_range_filters_history(self, auth_client, student_user, sample_wallets, food_category):
        """Giao dịch ngoài `[start_date, end_date]` không được tính vào API."""
        cash, _ = sample_wallets
        ExpenseTransaction.objects.create(
            user=student_user,
            wallet=cash,
            category=food_category,
            transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
            amount=Decimal("40000.00"),
            transaction_date=datetime(2026, 11, 10, 12, 0, tzinfo=VN_TZ),
            note="Trong khoảng",
        )
        ExpenseTransaction.objects.create(
            user=student_user,
            wallet=cash,
            category=food_category,
            transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
            amount=Decimal("777000.00"),
            transaction_date=datetime(2026, 9, 15, 12, 0, tzinfo=VN_TZ),
            note="Ngoài khoảng",
        )

        res_struct = auth_client.get(
            reverse("analytics-spending-structure"),
            {"start_date": "2026-11-01", "end_date": "2026-11-20"},
        )
        assert res_struct.status_code == status.HTTP_200_OK
        assert res_struct.data["data"]["summary"]["total_spent"] == 40000
        assert res_struct.data["data"]["summary"]["transaction_count"] == 1

        res_anom = auth_client.get(
            reverse("analytics-anomalies"),
            {"start_date": "2026-11-01", "end_date": "2026-11-20"},
        )
        assert res_anom.status_code == status.HTTP_200_OK
        assert res_anom.data["data"]["total_analyzed"] == 1

        # Ngày quá xa làm phép lùi cửa sổ tràn số: phải trả 400, không được 500.
        for route in ("burn-rate", "financial-health", "ml-risk", "spending-structure", "export"):
            too_old = auth_client.get(
                reverse(f"analytics-{route}"), {"reference_date": "0001-01-01"}
            )
            assert too_old.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.parametrize(
        ("route_name", "params"),
        [
            ("analytics-burn-rate", {"lookback_days": 0}),
            ("analytics-burn-rate", {"lookback_days": 95}),
            ("analytics-anomalies", {"start_date": "2026-11-25", "end_date": "2026-11-01"}),
            ("analytics-spending-structure", {"start_date": "2025-01-01", "end_date": "2026-11-01"}),
            ("analytics-financial-health", {"month": 13}),
            ("analytics-export", {"export_format": "pdf"}),
            ("analytics-export", {"start_date": "2026-11-25", "end_date": "2026-11-01"}),
        ],
    )
    def test_invalid_query_returns_400(self, auth_client, route_name, params):
        res = auth_client.get(reverse(route_name), params)
        assert res.status_code == status.HTTP_400_BAD_REQUEST
        assert res.data["success"] is False
        assert res.data["error_code"] == "validation_error"

    def test_other_user_data_never_leaks(self, db, food_category):
        """CS13: User A gọi cả 6 API kèm `?user_id=<B>` tuyệt đối không thấy dữ liệu của B."""
        user_a = UserAccount.objects.create_user(
            email="24520111@gm.uit.edu.vn",
            password="Password@123",
            student_code="24520111",
            full_name="Sinh Viên A",
        )
        user_b = UserAccount.objects.create_user(
            email="24520222@gm.uit.edu.vn",
            password="Password@123",
            student_code="24520222",
            full_name="Sinh Viên B",
        )
        wallet_a = Wallet.objects.create(user=user_a, name="Ví A", balance=Decimal("2000000"))
        wallet_b = Wallet.objects.create(user=user_b, name="Ví Bí Mật B", balance=Decimal("5000000"))
        cat_b = ExpenseCategory.objects.create(
            user=user_b,
            name="Danh Mục Bí Mật Của B",
            category_type=ExpenseCategory.CategoryType.EXPENSE,
            is_essential=False,
        )

        now = timezone.now()
        a_txs = [
            ExpenseTransaction.objects.create(
                user=user_a,
                wallet=wallet_a,
                category=food_category,
                transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
                amount=Decimal("40000"),
                transaction_date=now - timedelta(days=i),
                note=f"Chi của A {i}",
            )
            for i in range(10)
        ]
        b_txs = [
            ExpenseTransaction.objects.create(
                user=user_b,
                wallet=wallet_b,
                category=cat_b,
                transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
                amount=Decimal("45000") if i < 9 else Decimal("2950000"),
                transaction_date=now - timedelta(days=i),
                note=f"SECRET_B_NOTE_{i}",
            )
            for i in range(10)
        ]
        b_ids = {str(tx.id) for tx in b_txs}

        client = APIClient()
        client.force_authenticate(user=user_a)
        b_param = {"user_id": str(user_b.id)}

        for route_name in (
            "analytics-burn-rate",
            "analytics-anomalies",
            "analytics-financial-health",
            "analytics-spending-structure",
        ):
            res = client.get(reverse(route_name), b_param)
            assert res.status_code == status.HTTP_200_OK
            text = str(res.data)
            for bid in b_ids:
                assert bid not in text
            assert "Danh Mục Bí Mật Của B" not in text
            assert "2950000" not in text

        res_scan = client.post(
            reverse("analytics-anomalies-scan"),
            {"user_id": str(user_b.id)},
            format="json",
        )
        assert res_scan.status_code == status.HTTP_200_OK
        for bid in b_ids:
            assert bid not in str(res_scan.data)

        res_export = client.get(
            reverse("analytics-export"),
            {"export_format": "csv", "user_id": str(user_b.id)},
        )
        assert res_export.status_code == status.HTTP_200_OK
        csv_text = res_export.content.decode("utf-8-sig")
        for bid in b_ids:
            assert bid not in csv_text
        assert "SECRET_B_NOTE" not in csv_text
        assert str(a_txs[0].id) in csv_text

    def test_unauthenticated_401(self, api_client):
        """Chưa đăng nhập gọi bất kỳ endpoint nào trong 6 API đều trả 401."""
        assert api_client.get(reverse("analytics-burn-rate")).status_code == status.HTTP_401_UNAUTHORIZED
        assert api_client.get(reverse("analytics-anomalies")).status_code == status.HTTP_401_UNAUTHORIZED
        assert api_client.post(reverse("analytics-anomalies-scan")).status_code == status.HTTP_401_UNAUTHORIZED
        assert api_client.get(reverse("analytics-financial-health")).status_code == status.HTTP_401_UNAUTHORIZED
        assert api_client.get(reverse("analytics-spending-structure")).status_code == status.HTTP_401_UNAUTHORIZED
        assert api_client.get(reverse("analytics-export")).status_code == status.HTTP_401_UNAUTHORIZED

    def test_spending_structure_uses_pandas_groupby_pivot(
        self, auth_client, historical_transactions
    ):
        """`spending-structure` là thống kê mô tả thuần Pandas `groupby`/`pivot_table`."""
        res = auth_client.get(reverse("analytics-spending-structure"))
        assert res.status_code == status.HTTP_200_OK
        assert res.data["data"]["meta"]["method"] == "pandas_groupby_pivot"

    def test_query_count_bounded(
        self, student_user, historical_transactions, django_assert_max_num_queries
    ):
        """plan §7.6: Tổng số SQL query (kể cả JWT auth) trên `burn-rate` không vượt quá 5 (chống N+1)."""
        token = str(AccessToken.for_user(student_user))
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        with django_assert_max_num_queries(5):
            res = client.get(reverse("analytics-burn-rate"))
        assert res.status_code == status.HTTP_200_OK

    def test_export_filename_and_injection(
        self, auth_client, student_user, sample_wallets, food_category
    ):
        """CS14 + Q9.1–Q9.3: Đúng Content-Type, RFC 5987, đủ 2 sheet Excel và vô hiệu hóa `=HYPERLINK(...)`."""
        cash, _ = sample_wallets
        ExpenseTransaction.objects.create(
            user=student_user,
            wallet=cash,
            category=food_category,
            transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
            amount=Decimal("42000.00"),
            transaction_date=datetime(2026, 11, 12, 12, 0, tzinfo=VN_TZ),
            note='=HYPERLINK("http://evil.example","Click")',
        )
        # Giao dịch ngoài khoảng lọc -> không xuất hiện trong file
        ExpenseTransaction.objects.create(
            user=student_user,
            wallet=cash,
            category=food_category,
            transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
            amount=Decimal("55000.00"),
            transaction_date=datetime(2026, 10, 1, 12, 0, tzinfo=VN_TZ),
            note="Ngoài khoảng",
        )

        query = {
            "start_date": "2026-11-01",
            "end_date": "2026-11-23",
            "export_format": "csv",
        }
        csv_res = auth_client.get(reverse("analytics-export"), query)
        assert csv_res.status_code == status.HTTP_200_OK
        assert csv_res["Content-Type"].startswith("text/csv")
        assert 'filename="bao-cao-chi-tieu_22520999_2026-11-01_2026-11-23.csv"' in csv_res["Content-Disposition"]
        assert "filename*=UTF-8''" in csv_res["Content-Disposition"]

        csv_rows = list(csv.reader(io.StringIO(csv_res.content.decode("utf-8-sig"))))
        assert len(csv_rows) == 2
        assert csv_rows[1][7] == '\'=HYPERLINK("http://evil.example","Click")'

        query["export_format"] = "xlsx"
        xlsx_res = auth_client.get(reverse("analytics-export"), query)
        assert xlsx_res.status_code == status.HTTP_200_OK
        assert "spreadsheetml.sheet" in xlsx_res["Content-Type"]
        assert 'filename="bao-cao-chi-tieu_22520999_2026-11-01_2026-11-23.xlsx"' in xlsx_res["Content-Disposition"]
        assert "filename*=UTF-8''" in xlsx_res["Content-Disposition"]

        wb = load_workbook(io.BytesIO(xlsx_res.content))
        assert wb.sheetnames == ["GiaoDich", "TongHop"]
        tx_rows = list(wb["GiaoDich"].iter_rows(values_only=True))
        assert len(tx_rows) == 2
        assert tx_rows[1][7] == '\'=HYPERLINK("http://evil.example","Click")'

    def test_schema_generates_without_warnings(self, api_client):
        """plan §7.5: `/api/schema/` trả 200 JSON chứa đủ 6 route chuẩn + 3 alias `deprecated=True`."""
        res = api_client.get(reverse("schema"), HTTP_ACCEPT="application/json")
        assert res.status_code == status.HTTP_200_OK
        paths = res.data["paths"]

        canonical_ops = [
            ("/api/v1/analytics/burn-rate/", "get"),
            ("/api/v1/analytics/anomalies/", "get"),
            ("/api/v1/analytics/anomalies/scan/", "post"),
            ("/api/v1/analytics/financial-health/", "get"),
            ("/api/v1/analytics/spending-structure/", "get"),
            ("/api/v1/analytics/export/", "get"),
        ]
        for path, method in canonical_ops:
            assert path in paths
            assert method in paths[path]
            assert not paths[path][method].get("deprecated")

        for legacy_path in (
            "/api/v1/analytics/burn-rate-forecast/",
            "/api/v1/analytics/cashflow-forecast/",
            "/api/v1/analytics/detect-anomalies/",
        ):
            assert legacy_path in paths
            assert paths[legacy_path]["get"].get("deprecated") is True
        assert paths["/api/v1/analytics/detect-anomalies/"]["post"].get("deprecated") is True

    def test_seed_students_24520001_and_24520004_smoke_all_6_endpoints(self, api_client, tmp_path):
        """DoD Pha 4: 6 endpoint chạy được với 2 tài khoản seed `24520001` và `24520004`."""
        call_command(
            "seed_data",
            reset=True,
            seed=221,
            csv_path=str(tmp_path / "seed_smoke.csv"),
            verbosity=0,
        )

        for code in ("24520001", "24520004"):
            user = UserAccount.objects.get(student_code=code)
            token = str(AccessToken.for_user(user))
            client = APIClient()
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

            ref_params = {"reference_date": "2026-11-23"}
            assert client.get(reverse("analytics-burn-rate"), ref_params).status_code == 200
            assert client.get(reverse("analytics-anomalies"), ref_params).status_code == 200
            assert client.post(reverse("analytics-anomalies-scan"), ref_params, format="json").status_code == 200
            assert client.get(reverse("analytics-financial-health"), ref_params).status_code == 200
            assert client.get(reverse("analytics-spending-structure"), ref_params).status_code == 200
            export_res = client.get(
                reverse("analytics-export"),
                {"export_format": "xlsx", "reference_date": "2026-11-23"},
            )
            assert export_res.status_code == 200

        dash_res = api_client.get(
            reverse("web-dashboard"),
            {"student": "24520001", "reference_date": "2026-11-23"},
        )
        assert dash_res.status_code == status.HTTP_200_OK
