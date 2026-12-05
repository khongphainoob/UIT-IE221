"""Tests cho tầng `AnalyticsService` & ràng buộc bảo mật `Repository`."""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from apps.finance.engines.contracts import VN_TZ
from apps.finance.models import ExpenseCategory, ExpenseTransaction
from apps.finance.repositories import (
    BudgetRepository,
    TransactionRepository,
    WalletRepository,
)
from apps.finance.services import AnalyticsService
from core.exceptions import DomainValidationException


@pytest.mark.django_db
class TestAnalyticsService:
    def test_repository_user_id_is_keyword_only(self, student_user):
        """E5: Quên `user_id=` khi gọi Repository analytics phải ném `TypeError` ngay."""
        with pytest.raises(TypeError):
            WalletRepository().get_total_balance(student_user.id)  # type: ignore[misc]
        with pytest.raises(TypeError):
            TransactionRepository().get_expense_history(student_user.id)  # type: ignore[misc]
        with pytest.raises(TypeError):
            TransactionRepository().get_expense_records_for_analytics(student_user.id)  # type: ignore[misc]
        with pytest.raises(TypeError):
            BudgetRepository().get_fixed_category_ids(student_user.id)  # type: ignore[misc]

    def test_analytics_service_accepts_injected_repositories(self, student_user):
        """Kiểm tra Dependency Injection qua `__init__` của `AnalyticsService`."""

        class StubTxRepo:
            def get_expense_history(self, *, user_id, start=None, end=None, tz=VN_TZ):
                return []

        class StubWalletRepo:
            def get_total_balance(self, *, user_id):
                return Decimal("900000")

        class StubBudgetRepo:
            def get_fixed_category_ids(self, *, user_id):
                return frozenset()

            def get_pending_fixed_bills_total(self, *, user_id, reference_date):
                return Decimal("0")

        svc = AnalyticsService(
            transaction_repo=StubTxRepo(),  # type: ignore[arg-type]
            wallet_repo=StubWalletRepo(),  # type: ignore[arg-type]
            budget_repo=StubBudgetRepo(),  # type: ignore[arg-type]
        )
        res = svc.forecast_burn_rate(
            user_id=student_user.id, reference_date=date(2026, 11, 20)
        )
        assert res.current_balance == Decimal("900000")
        assert res.status == "INSUFFICIENT_DATA"

    def test_spending_structure_empty_window(self, student_user):
        data = AnalyticsService().spending_structure(
            user_id=student_user.id,
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 10),
        )
        assert data["status"] == "INSUFFICIENT_DATA"
        assert data["summary"]["total_spent"] == 0
        assert data["by_category"] == []
        assert data["by_week"] == []

    def test_spending_structure_groupby_and_pivot(
        self, student_user, sample_wallets, food_category
    ):
        cash, _ = sample_wallets
        ent_cat = ExpenseCategory.objects.create(
            name="Giải trí & Trà sữa",
            category_type=ExpenseCategory.CategoryType.EXPENSE,
            is_essential=False,
        )
        # Tuần 1 (bắt đầu Thứ Hai 2026-11-02)
        ExpenseTransaction.objects.create(
            user=student_user,
            wallet=cash,
            category=food_category,
            transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
            amount=Decimal("40000.00"),
            transaction_date=datetime(2026, 11, 3, 12, 0, tzinfo=VN_TZ),
            note="Cơm tuần 1",
        )
        # Tuần 2 (bắt đầu Thứ Hai 2026-11-09)
        ExpenseTransaction.objects.create(
            user=student_user,
            wallet=cash,
            category=ent_cat,
            transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
            amount=Decimal("60000.00"),
            transaction_date=datetime(2026, 11, 11, 19, 0, tzinfo=VN_TZ),
            note="Trà sữa tuần 2",
        )
        # Ngoài khoảng lọc (tháng 10)
        ExpenseTransaction.objects.create(
            user=student_user,
            wallet=cash,
            category=ent_cat,
            transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
            amount=Decimal("500000.00"),
            transaction_date=datetime(2026, 10, 15, 19, 0, tzinfo=VN_TZ),
            note="Ngoài cửa sổ",
        )

        data = AnalyticsService().spending_structure(
            user_id=student_user.id,
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 15),
        )
        assert data["status"] == "OK"
        assert data["meta"]["method"] == "pandas_groupby_pivot"
        assert data["summary"] == {
            "total_spent": 100000,
            "essential_spent": 40000,
            "non_essential_spent": 60000,
            "essential_percentage": 40.0,
            "non_essential_percentage": 60.0,
            "transaction_count": 2,
        }
        assert [c["category"] for c in data["by_category"]] == [
            "Giải trí & Trà sữa",
            "Ăn uống căn tin",
        ]
        assert data["by_week"] == [
            {"week_start": "2026-11-02", "essential": 40000, "non_essential": 0, "total": 40000},
            {"week_start": "2026-11-09", "essential": 0, "non_essential": 60000, "total": 60000},
        ]

    def test_service_translates_invalid_input_to_domain_validation(self, student_user):
        svc = AnalyticsService()
        with pytest.raises(DomainValidationException):
            svc.forecast_burn_rate(user_id=student_user.id, lookback_days=2)
        with pytest.raises(DomainValidationException):
            svc.spending_structure(
                user_id=student_user.id,
                start_date=date(2026, 11, 20),
                end_date=date(2026, 11, 10),
            )
        with pytest.raises(DomainValidationException):
            svc.build_export(user_id=student_user.id, export_format="pdf")

    def test_build_export_filters_range_and_neutralizes_injection(
        self, student_user, sample_wallets, food_category
    ):
        cash, _ = sample_wallets
        ExpenseTransaction.objects.create(
            user=student_user,
            wallet=cash,
            category=food_category,
            transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
            amount=Decimal("45000.00"),
            transaction_date=datetime(2026, 11, 10, 12, 0, tzinfo=VN_TZ),
            note='=HYPERLINK("http://evil.example","Click")',
        )
        ExpenseTransaction.objects.create(
            user=student_user,
            wallet=cash,
            category=food_category,
            transaction_type=ExpenseTransaction.TransactionType.EXPENSE,
            amount=Decimal("90000.00"),
            transaction_date=datetime(2026, 10, 1, 12, 0, tzinfo=VN_TZ),
            note="Ngoài khoảng lọc",
        )

        svc = AnalyticsService()
        csv_payload = svc.build_export(
            user_id=student_user.id,
            student_code=student_user.student_code,
            export_format="csv",
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 15),
        )
        assert csv_payload.filename == "bao-cao-chi-tieu_22520999_2026-11-01_2026-11-15.csv"
        assert "filename*=UTF-8''" in csv_payload.content_disposition
        rows = list(csv.reader(io.StringIO(csv_payload.content.decode("utf-8-sig"))))
        assert len(rows) == 2
        assert rows[1][7] == '\'=HYPERLINK("http://evil.example","Click")'

        xlsx_payload = svc.build_export(
            user_id=student_user.id,
            student_code=student_user.student_code,
            export_format="xlsx",
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 15),
        )
        wb = load_workbook(io.BytesIO(xlsx_payload.content))
        assert wb.sheetnames == ["GiaoDich", "TongHop"]
        assert wb["GiaoDich"].max_row == 2
