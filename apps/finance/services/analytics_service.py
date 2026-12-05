"""Analytics Service (Business Logic / Orchestration Layer) cho Module 5.

Đóng vai trò cầu nối giữa tầng View (HTTP) với Repository (DB) và Engine (Python thuần):
- Nhận các Repository qua `__init__` (Dependency Injection) để dễ mock/kiểm thử.
- Lấy dữ liệu theo đúng `user_id` từ Repository (kiểu `Decimal`, datetime aware).
- Điều phối kết quả giữa các Engine (ví dụ truyền `days_until_exhaustion` từ `BurnRateResult`
  sang `FinancialHealthScorer` thay vì lồng engine bên trong engine).
- Dịch `InvalidEngineInputError` từ tầng Engine thuần Python sang `DomainValidationException`
  để `custom_exception_handler` trả về HTTP 400 chuẩn envelope.
"""
from __future__ import annotations

import calendar
import logging
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Final
from urllib.parse import quote
from uuid import UUID

import numpy as np
import pandas as pd
from django.db import transaction
from django.utils import timezone

from apps.finance.engines.anomaly_engine import SpendingAnomalyDetector
from apps.finance.engines.burn_rate_engine import BurnRateForecaster, DEFAULT_LOOKBACK_DAYS
from apps.finance.engines.contracts import (
    AnalysisStatus,
    AnomalyResult,
    BurnRateResult,
    EngineMeta,
    HealthScoreResult,
    MLRiskResult,
    ModelProvider,
    VN_TZ,
)
from apps.finance.engines.exceptions import InvalidEngineInputError
from apps.finance.engines.exporters import CSVReportExporter, ExcelReportExporter
from apps.finance.engines.health_score import FinancialHealthScorer
from apps.finance.engines.ml_risk import MLRiskClassifier
from apps.finance.engines.model_registry import MLModelRegistry
from apps.finance.engines.risk_features import DEFAULT_RISK_WINDOW_DAYS
from apps.finance.engines.validation import validate_transactions
from apps.finance.repositories.budget_repo import BudgetRepository
from apps.finance.repositories.transaction_repo import TransactionRepository
from apps.finance.repositories.wallet_repo import WalletRepository
from core.exceptions import DomainValidationException, ModelUnavailableException

logger = logging.getLogger("finance.analytics")

DEFAULT_DATE_WINDOW_DAYS: Final[int] = 30
MAX_DATE_RANGE_DAYS: Final[int] = 366
SPENDING_STRUCTURE_ENGINE_VERSION: Final[str] = "2.0.0"


@dataclass(frozen=True, slots=True)
class ExportReportPayload:
    """Dữ liệu file xuất báo cáo kèm metadata HTTP (`Content-Type`, RFC 5987 `Content-Disposition`)."""

    content: bytes
    content_type: str
    filename: str
    content_disposition: str
    row_count: int


def _round_vnd_int(value: Decimal | float) -> int:
    """Làm tròn số tiền `Decimal` về số nguyên đồng VNĐ (`ROUND_HALF_UP`)."""
    dec = value if isinstance(value, Decimal) else Decimal(str(value))
    return int(dec.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _resolve_date_window(
    start_date: date | None,
    end_date: date | None,
    reference_date: date | None,
    *,
    default_days: int = DEFAULT_DATE_WINDOW_DAYS,
) -> tuple[date, date]:
    """Chuẩn hóa và kiểm tra khoảng ngày `[effective_start, effective_end]` tối đa 366 ngày."""
    effective_end = end_date or reference_date or timezone.localdate()
    effective_start = start_date or (effective_end - timedelta(days=default_days - 1))
    _validate_date_bounds(effective_start, effective_end)
    return effective_start, effective_end


def _validate_date_bounds(start_date: date | None, end_date: date | None) -> None:
    """Kiểm tra `start_date <= end_date` và độ dài khoảng ngày `<= 366`."""
    if start_date is None or end_date is None:
        return
    if start_date > end_date:
        raise DomainValidationException(
            detail={
                "start_date": ["start_date phải nhỏ hơn hoặc bằng end_date."],
            }
        )
    if (end_date - start_date).days > MAX_DATE_RANGE_DAYS:
        raise DomainValidationException(
            detail={
                "end_date": [
                    f"Khoảng thời gian phân tích không được vượt quá {MAX_DATE_RANGE_DAYS} ngày."
                ],
            }
        )


class AnalyticsService:
    """Service điều phối các bài toán phân tích tài chính & xuất báo cáo của Module 5."""

    def __init__(
        self,
        transaction_repo: TransactionRepository | None = None,
        wallet_repo: WalletRepository | None = None,
        budget_repo: BudgetRepository | None = None,
        model_provider: ModelProvider | None = None,
    ) -> None:
        self.transaction_repo = transaction_repo or TransactionRepository()
        self.wallet_repo = wallet_repo or WalletRepository()
        self.budget_repo = budget_repo or BudgetRepository()
        # Chỉ lấy Singleton khi thật sự cần (lazy) để các API khác không phụ thuộc file model.
        self._model_provider = model_provider

    @property
    def model_provider(self) -> ModelProvider:
        """Nguồn mô hình ML: mặc định là Singleton `MLModelRegistry` (nạp `.joblib` 1 lần / process)."""
        if self._model_provider is None:
            self._model_provider = MLModelRegistry.get_instance()
        return self._model_provider

    def forecast_burn_rate(
        self,
        *,
        user_id: UUID | str,
        reference_date: date | None = None,
        lookback_days: int = DEFAULT_LOOKBACK_DAYS,
        safety_buffer: Decimal = Decimal("0"),
    ) -> BurnRateResult:
        """Dự báo tốc độ chi tiêu biến đổi & ngày cạn ví cho `user_id` tại `reference_date`.

        Vì sao tối ưu truy vấn: Chỉ thực hiện 4 truy vấn DB qua Repository
        (`get_total_balance`, `get_fixed_category_ids`, `get_pending_fixed_bills_total`,
        `get_expense_history`) để tổng truy vấn của endpoint `burn-rate` luôn `<= 5` (chống N+1).
        """
        if not (7 <= lookback_days <= 90):
            raise DomainValidationException(
                detail={"lookback_days": ["lookback_days phải nằm trong khoảng 7 đến 90 ngày."]}
            )

        ref_date = reference_date or timezone.localdate()
        window_start = ref_date - timedelta(days=lookback_days - 1)

        total_balance = self.wallet_repo.get_total_balance(user_id=user_id)
        fixed_category_ids = self.budget_repo.get_fixed_category_ids(user_id=user_id)
        pending_fixed_bills = self.budget_repo.get_pending_fixed_bills_total(
            user_id=user_id, reference_date=ref_date
        )
        expense_records = self.transaction_repo.get_expense_history(
            user_id=user_id,
            start=window_start,
            end=ref_date,
            tz=VN_TZ,
        )

        try:
            forecaster = BurnRateForecaster(
                reference_date=ref_date,
                tz=VN_TZ,
                current_balance=total_balance,
                pending_fixed_bills=pending_fixed_bills,
                fixed_category_ids=fixed_category_ids,
                lookback_days=lookback_days,
                safety_buffer=safety_buffer,
            )
            return forecaster.analyze(expense_records)
        except InvalidEngineInputError as exc:
            raise DomainValidationException(
                detail={"errors": exc.errors, "message": str(exc)}
            ) from exc

    def detect_anomalies(
        self,
        *,
        user_id: UUID | str,
        start_date: date | None = None,
        end_date: date | None = None,
        reference_date: date | None = None,
    ) -> AnomalyResult:
        """Phát hiện giao dịch bất thường (chỉ đọc, không ghi DB)."""
        ref_date = reference_date or end_date or timezone.localdate()
        effective_end = end_date or ref_date
        _validate_date_bounds(start_date, effective_end)

        fixed_category_ids = self.budget_repo.get_fixed_category_ids(user_id=user_id)
        expense_records = self.transaction_repo.get_expense_history(
            user_id=user_id,
            start=start_date,
            end=effective_end,
            tz=VN_TZ,
        )
        try:
            detector = SpendingAnomalyDetector(
                reference_date=ref_date,
                tz=VN_TZ,
                fixed_category_ids=fixed_category_ids,
            )
            return detector.analyze(expense_records)
        except InvalidEngineInputError as exc:
            raise DomainValidationException(
                detail={"errors": exc.errors, "message": str(exc)}
            ) from exc

    @transaction.atomic
    def scan_anomalies(
        self,
        *,
        user_id: UUID | str,
        start_date: date | None = None,
        end_date: date | None = None,
        reference_date: date | None = None,
    ) -> tuple[AnomalyResult, list[str]]:
        """Quét giao dịch bất thường và lưu cờ `is_anomaly` + `BudgetAlertLog` một cách idempotent.

        Vì sao idempotent (CS12 / Q8.3):
        - So sánh danh sách ID bị detector gắn cờ với `already_flagged_ids` từ lịch sử vừa truy vấn,
          chỉ xử lý các `new_ids` chưa được gắn cờ trước đó.
        - `bulk_update_anomaly_flags` cập nhật hàng loạt trong 1 lệnh SQL (tự gán `updated_at`).
        - `create_anomaly_alert_if_absent` kiểm tra đã có `BudgetAlertLog(ANOMALY)` gắn `transaction_id`
          hay chưa trước khi tạo mới nên bấm "Quét" nhiều lần liên tiếp vẫn không sinh alert trùng.
        - Toàn bộ bọc trong `@transaction.atomic`: nếu tạo alert gặp lỗi ở bước bất kỳ, cả cờ
          `is_anomaly` lẫn các alert vừa chèn đều được rollback hoàn toàn.

        Input:   `user_id` (bắt buộc), `start_date`, `end_date`, `reference_date`.
        Output:  Tuple `(AnomalyResult, new_ids)` với `new_ids` là danh sách ID mới gắn cờ ở lần chạy này.
        Giới hạn: Nếu hai request đồng thời chạy song song cùng mili giây trên DB SQLite/Postgres mà
                 chưa khóa hàng hoặc thiếu UniqueConstraint có điều kiện, cả hai có thể cùng đọc thấy
                 `new_ids` (cần khóa `select_for_update` hoặc constraint mức DB nếu muốn chặn tuyệt đối).
        """
        ref_date = reference_date or end_date or timezone.localdate()
        effective_end = end_date or ref_date
        _validate_date_bounds(start_date, effective_end)

        fixed_category_ids = self.budget_repo.get_fixed_category_ids(user_id=user_id)
        expense_records = self.transaction_repo.get_expense_history(
            user_id=user_id,
            start=start_date,
            end=effective_end,
            tz=VN_TZ,
        )

        try:
            detector = SpendingAnomalyDetector(
                reference_date=ref_date,
                tz=VN_TZ,
                fixed_category_ids=fixed_category_ids,
            )
            result = detector.analyze(expense_records)
        except InvalidEngineInputError as exc:
            raise DomainValidationException(
                detail={"errors": exc.errors, "message": str(exc)}
            ) from exc

        already_flagged_ids = {
            str(row["id"]) for row in expense_records if bool(row.get("is_anomaly"))
        }
        findings_by_id = {finding.id: finding for finding in result.anomalies}
        new_ids = sorted(tid for tid in findings_by_id if tid not in already_flagged_ids)

        if new_ids:
            self.transaction_repo.bulk_update_anomaly_flags(
                user_id=user_id,
                score_by_tx_id={tid: findings_by_id[tid].anomaly_score for tid in new_ids},
            )
            for tid in new_ids:
                finding = findings_by_id[tid]
                self.budget_repo.create_anomaly_alert_if_absent(
                    user_id=user_id,
                    transaction_id=tid,
                    message=f"[CẢNH BÁO BẤT THƯỜNG v{result.meta.version}] {finding.reason}",
                )
                logger.info(
                    "anomaly_flagged",
                    extra={
                        "user_id": str(user_id),
                        "transaction_id": tid,
                        "robust_z": finding.robust_z,
                        "version": result.meta.version,
                    },
                )

        return result, new_ids

    def financial_health(
        self,
        *,
        user_id: UUID | str,
        reference_date: date | None = None,
        month: int | None = None,
        year: int | None = None,
    ) -> HealthScoreResult:
        """Tính điểm Sức khỏe Tài chính theo tháng (phối hợp BurnRateForecaster + FinancialHealthScorer)."""
        today = timezone.localdate()
        if reference_date is not None:
            ref_date = reference_date
        elif month is not None or year is not None:
            target_year = year or today.year
            target_month = month or today.month
            if target_year == today.year and target_month == today.month:
                ref_date = today
            else:
                _, last_day = calendar.monthrange(target_year, target_month)
                ref_date = date(target_year, target_month, last_day)
        else:
            ref_date = today

        burn_result = self.forecast_burn_rate(user_id=user_id, reference_date=ref_date)
        month_start = date(ref_date.year, ref_date.month, 1)
        month_expenses = self.transaction_repo.get_expense_history(
            user_id=user_id,
            start=month_start,
            end=ref_date,
            tz=VN_TZ,
        )
        monthly_budget_limit = self.budget_repo.get_month_budget_limit(
            user_id=user_id, month=ref_date.month, year=ref_date.year
        )
        income_mtd = self.transaction_repo.get_monthly_income_sum(
            user_id=user_id,
            month=ref_date.month,
            year=ref_date.year,
            end_date=ref_date,
            tz=VN_TZ,
        )

        try:
            scorer = FinancialHealthScorer(
                reference_date=ref_date,
                tz=VN_TZ,
                monthly_budget_limit=monthly_budget_limit,
                income_mtd=income_mtd if income_mtd > Decimal("0") else None,
                days_until_exhaustion=burn_result.days_until_exhaustion,
                remaining_days_in_month=burn_result.remaining_days_in_month,
                burn_status=burn_result.status,
                recommended_daily_limit=burn_result.recommended_daily_limit,
            )
            return scorer.analyze(month_expenses)
        except InvalidEngineInputError as exc:
            raise DomainValidationException(
                detail={"errors": exc.errors, "message": str(exc)}
            ) from exc

    def ml_risk(
        self,
        *,
        user_id: UUID | str,
        reference_date: date | None = None,
    ) -> MLRiskResult:
        """Dự đoán rủi ro tài chính bằng RandomForest (train trên Berka) — tín hiệu THAM KHẢO.

        Truy vấn DB (3 lần qua Repository): tổng số dư ví, danh mục cố định, dòng tiền Thu/Chi
        từ đầu cửa sổ 60 ngày tới hiện tại. Mô hình được nạp 1 lần qua `MLModelRegistry`.
        """
        ref_date = reference_date or timezone.localdate()
        window_start = ref_date - timedelta(days=DEFAULT_RISK_WINDOW_DAYS - 1)
        total_balance = self.wallet_repo.get_total_balance(user_id=user_id)
        fixed_category_ids = self.budget_repo.get_fixed_category_ids(user_id=user_id)
        cashflows = self.transaction_repo.get_cashflow_history(
            user_id=user_id, start=window_start, tz=VN_TZ
        )
        try:
            classifier = MLRiskClassifier(
                reference_date=ref_date,
                tz=VN_TZ,
                current_balance=total_balance,
                model_provider=self.model_provider,
                fixed_category_ids=fixed_category_ids,
            )
            return classifier.analyze(cashflows)
        except FileNotFoundError as exc:
            logger.error("Thiếu artifact mô hình rủi ro: %s", exc)
            raise ModelUnavailableException(
                detail="Mô hình rủi ro chưa được huấn luyện trên máy chủ (thiếu artifacts/risk_rf_berka.joblib)."
            ) from exc
        except InvalidEngineInputError as exc:
            raise DomainValidationException(
                detail={"errors": exc.errors, "message": str(exc)}
            ) from exc

    def spending_structure(
        self,
        *,
        user_id: UUID | str,
        start_date: date | None = None,
        end_date: date | None = None,
        reference_date: date | None = None,
    ) -> dict[str, Any]:
        """Thống kê cơ cấu chi tiêu Thiết yếu vs Không thiết yếu bằng Pandas `groupby` và `pivot_table`.

        Vì sao tách riêng khỏi ML (plan §7.1):
        - Đây là bài toán thống kê mô tả thuần túy theo danh mục và theo tuần, không cần
          mô hình học máy nào.
        Input:   `user_id` (bắt buộc), `start_date`, `end_date`, `reference_date` (mặc định 30 ngày gần nhất).
        Output:  Dict JSON-safe gồm `status`, `meta`, `summary`, `by_category`, `by_week`.
        Giới hạn: Khoản nào thuộc danh mục chưa gắn `is_essential` được mặc định coi là thiết yếu (`True`).
        """
        effective_start, effective_end = _resolve_date_window(
            start_date, end_date, reference_date
        )
        expense_records = self.transaction_repo.get_expense_history(
            user_id=user_id,
            start=effective_start,
            end=effective_end,
            tz=VN_TZ,
        )

        try:
            df = validate_transactions(expense_records, tz=VN_TZ)
        except InvalidEngineInputError as exc:
            raise DomainValidationException(
                detail={"errors": exc.errors, "message": str(exc)}
            ) from exc

        warnings = tuple(df.attrs.get("validation_warnings", ()))

        if df.empty:
            meta = EngineMeta(
                engine="spending_structure",
                version=SPENDING_STRUCTURE_ENGINE_VERSION,
                method="pandas_groupby_pivot",
                params={"default_window_days": DEFAULT_DATE_WINDOW_DAYS},
                reference_date=effective_end,
                window_start=effective_start,
                window_end=effective_end,
                n_input_rows=0,
                warnings=warnings,
            )
            return {
                "status": AnalysisStatus.INSUFFICIENT_DATA.value,
                "meta": meta.to_dict(),
                "summary": {
                    "total_spent": 0,
                    "essential_spent": 0,
                    "non_essential_spent": 0,
                    "essential_percentage": 0.0,
                    "non_essential_percentage": 0.0,
                    "transaction_count": 0,
                },
                "by_category": [],
                "by_week": [],
            }

        work = df.copy()
        if "category__name" in work.columns:
            work["category_label"] = (
                work["category__name"].fillna("Chưa phân loại").replace("", "Chưa phân loại")
            )
        else:
            work["category_label"] = "Chưa phân loại"

        if "category__is_essential" in work.columns:
            work["is_essential"] = work["category__is_essential"].fillna(True).astype(bool)
        else:
            work["is_essential"] = True

        # Tính tổng bằng Decimal để tránh sai số dấu phẩy động ở summary.
        total_dec = sum((Decimal(str(r["amount"])) for r in expense_records), Decimal("0"))
        ess_dec = sum(
            (
                Decimal(str(r["amount"]))
                for r in expense_records
                if bool(
                    True
                    if r.get("category__is_essential") is None
                    else r.get("category__is_essential")
                )
            ),
            Decimal("0"),
        )
        non_ess_dec = total_dec - ess_dec

        total_spent = _round_vnd_int(total_dec)
        essential_spent = _round_vnd_int(ess_dec)
        non_essential_spent = max(total_spent - essential_spent, 0)
        essential_pct = (
            round(float(ess_dec / total_dec) * 100.0, 1) if total_dec > Decimal("0") else 0.0
        )
        non_essential_pct = (
            round(100.0 - essential_pct, 1) if total_dec > Decimal("0") else 0.0
        )

        # GroupBy theo danh mục & cờ thiết yếu
        grouped_cat = (
            work.groupby(["category_label", "is_essential"], as_index=False)["amount"]
            .agg(transaction_count="size", total_amount="sum")
            .sort_values(
                by=["total_amount", "category_label"],
                ascending=[False, True],
                kind="mergesort",
            )
        )
        total_f = float(total_dec)
        by_category = [
            {
                "category": str(row["category_label"]),
                "is_essential": bool(row["is_essential"]),
                "transaction_count": int(row["transaction_count"]),
                "amount": _round_vnd_int(row["total_amount"]),
                "percentage": (
                    round(float(row["total_amount"]) / total_f * 100.0, 1)
                    if total_f > 0
                    else 0.0
                ),
            }
            for row in grouped_cat.to_dict("records")
        ]

        # Pivot table theo tuần (bắt đầu Thứ Hai theo giờ địa phương VN_TZ)
        local_dt = work["transaction_date"].dt.tz_convert(VN_TZ)
        week_monday = local_dt.dt.normalize() - pd.to_timedelta(
            local_dt.dt.day_of_week, unit="D"
        )
        work["week_start"] = week_monday.dt.strftime("%Y-%m-%d")
        work["spend_type"] = np.where(work["is_essential"], "essential", "non_essential")

        weekly_pivot = pd.pivot_table(
            work,
            values="amount",
            index="week_start",
            columns="spend_type",
            aggfunc="sum",
            fill_value=0.0,
        ).sort_index()

        by_week = []
        for week_start_str, row in weekly_pivot.iterrows():
            ess_val = _round_vnd_int(float(row.get("essential", 0.0)))
            non_ess_val = _round_vnd_int(float(row.get("non_essential", 0.0)))
            by_week.append(
                {
                    "week_start": str(week_start_str),
                    "essential": ess_val,
                    "non_essential": non_ess_val,
                    "total": ess_val + non_ess_val,
                }
            )

        meta = EngineMeta(
            engine="spending_structure",
            version=SPENDING_STRUCTURE_ENGINE_VERSION,
            method="pandas_groupby_pivot",
            params={"default_window_days": DEFAULT_DATE_WINDOW_DAYS},
            reference_date=effective_end,
            window_start=effective_start,
            window_end=effective_end,
            n_input_rows=len(work),
            warnings=warnings,
        )
        return {
            "status": AnalysisStatus.OK.value,
            "meta": meta.to_dict(),
            "summary": {
                "total_spent": total_spent,
                "essential_spent": essential_spent,
                "non_essential_spent": non_essential_spent,
                "essential_percentage": essential_pct,
                "non_essential_percentage": non_essential_pct,
                "transaction_count": int(len(work)),
            },
            "by_category": by_category,
            "by_week": by_week,
        }

    def build_export(
        self,
        *,
        user_id: UUID | str,
        student_code: str | None = None,
        export_format: str = "csv",
        start_date: date | None = None,
        end_date: date | None = None,
        reference_date: date | None = None,
    ) -> ExportReportPayload:
        """Tạo payload báo cáo CSV/Excel an toàn trước formula injection và chuẩn hóa header RFC 5987.

        Vì sao đặt ở Service: Tầng View chỉ cần validate query và trả `HttpResponse` từ
        `ExportReportPayload`, không trực tiếp gọi Repository hay Exporter.
        """
        fmt = (export_format or "csv").strip().lower()
        if fmt not in ("csv", "xlsx"):
            raise DomainValidationException(
                detail={"export_format": ["Định dạng chỉ hỗ trợ 'csv' hoặc 'xlsx'."]}
            )

        effective_start, effective_end = _resolve_date_window(
            start_date, end_date, reference_date
        )
        expense_records = self.transaction_repo.get_expense_history(
            user_id=user_id,
            start=effective_start,
            end=effective_end,
            tz=VN_TZ,
        )

        total_dec = sum((Decimal(str(r["amount"])) for r in expense_records), Decimal("0"))
        ess_dec = sum(
            (
                Decimal(str(r["amount"]))
                for r in expense_records
                if bool(
                    True
                    if r.get("category__is_essential") is None
                    else r.get("category__is_essential")
                )
            ),
            Decimal("0"),
        )
        total_spent = _round_vnd_int(total_dec)
        essential_spent = _round_vnd_int(ess_dec)
        non_essential_spent = max(total_spent - essential_spent, 0)

        burn_result = self.forecast_burn_rate(user_id=user_id, reference_date=effective_end)
        health_result = self.financial_health(user_id=user_id, reference_date=effective_end)

        raw_code = (student_code or "").strip()
        safe_code = re.sub(r"[^A-Za-z0-9_-]", "", raw_code) or "student"

        summary = {
            "student_code": safe_code,
            "start_date": effective_start.isoformat(),
            "end_date": effective_end.isoformat(),
            "transaction_count": len(expense_records),
            "current_balance": burn_result.current_balance,
            "total_spent": total_spent,
            "essential_spent": essential_spent,
            "non_essential_spent": non_essential_spent,
            "daily_burn_rate": burn_result.daily_burn_rate,
            "predicted_exhaustion_date": (
                burn_result.predicted_exhaustion_date.isoformat()
                if burn_result.predicted_exhaustion_date
                else None
            ),
            "financial_health_score": health_result.financial_health_score,
            "risk_level": health_result.risk_level.value,
            "engine_version": f"{burn_result.meta.version}/{health_result.meta.version}",
        }

        exporter = (
            ExcelReportExporter(transactions=expense_records, summary=summary)
            if fmt == "xlsx"
            else CSVReportExporter(transactions=expense_records, summary=summary)
        )
        file_bytes = exporter.generate()

        ext = exporter.file_extension
        ascii_filename = (
            f"bao-cao-chi-tieu_{safe_code}_{effective_start.isoformat()}_{effective_end.isoformat()}.{ext}"
        )
        utf8_filename = (
            f"báo-cáo-chi-tiêu_{safe_code}_{effective_start.isoformat()}_{effective_end.isoformat()}.{ext}"
        )
        content_disposition = (
            f'attachment; filename="{ascii_filename}"; '
            f"filename*=UTF-8''{quote(utf8_filename, safe='')}"
        )

        return ExportReportPayload(
            content=file_bytes,
            content_type=exporter.content_type,
            filename=ascii_filename,
            content_disposition=content_disposition,
            row_count=len(expense_records),
        )
