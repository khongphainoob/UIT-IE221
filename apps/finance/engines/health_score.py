"""Engine 3: Chấm điểm Sức khỏe Tài chính theo tháng (`FinancialHealthScorer` — W4.03).

Thiết kế minh bạch (sửa G3, CS11, Q6.1–Q6.7):
- Chỉ tính trên các giao dịch thuộc **tháng của `reference_date`** (không cộng dồn 60 ngày lịch sử như code cũ).
- Gồm 5 thành phần có trọng số cố định (30% / 30% / 20% / 10% / 10%), kèm cơ chế tự động loại bỏ thành phần
  thiếu dữ liệu và chuẩn hóa lại trọng số về tổng `1.0` thay vì âm thầm chấm 100 điểm.
- Nhận `days_until_exhaustion` / `burn_status` từ tầng `AnalyticsService` (tránh engine lồng engine).
- Ánh xạ dải điểm sang `RiskLevel` (`>= 75 SAFE`, `50–74 WARNING`, `< 50 HIGH_RISK_BROKE`) và chọn `SavingStrategy`.
"""
from __future__ import annotations

import calendar
from datetime import date, tzinfo
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, ClassVar, Final

import pandas as pd

from apps.finance.engines.base_analyzer import BaseFinancialAnalyzer
from apps.finance.engines.contracts import (
    AnalysisStatus,
    EngineMeta,
    HealthComponentScore,
    HealthScoreResult,
    RiskLevel,
    VN_TZ,
)
from apps.finance.engines.exceptions import InvalidEngineInputError
from apps.finance.engines.risk_classifier import (
    BalancedEarlyMonthStrategy,
    EmergencyEndOfMonthStrategy,
    SavingStrategy,
)

# Trọng số mặc định của 5 thành phần (quy tắc chuyên gia kết hợp 50/30/20, tổng = 1.0)
WEIGHT_BUDGET_PACE: Final[float] = 0.30
WEIGHT_RUNWAY: Final[float] = 0.30
WEIGHT_ESSENTIAL_MIX: Final[float] = 0.20
WEIGHT_ANOMALY_RATE: Final[float] = 0.10
WEIGHT_CASHFLOW: Final[float] = 0.10

# Ngưỡng dải điểm phân loại rủi ro (quyết định D2)
SAFE_MIN_SCORE: Final[int] = 75
WARNING_MIN_SCORE: Final[int] = 50

# Tham số quy đổi từng thành phần về thang 0..100
PACE_FULL_SCORE_MAX: Final[float] = 1.0
PACE_ZERO_SCORE_AT: Final[float] = 2.0
NON_ESSENTIAL_IDEAL_MAX: Final[float] = 0.30
NON_ESSENTIAL_ZERO_AT: Final[float] = 0.70
ANOMALY_RATE_ZERO_AT: Final[float] = 0.10
CASHFLOW_MIN_CLAMP: Final[float] = -1.0
CASHFLOW_MAX_CLAMP: Final[float] = 0.20


def _coerce_optional_decimal(
    value: Decimal | int | str | None, *, field_name: str
) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, (bool, float)):
        raise InvalidEngineInputError(
            [
                {
                    "row": None,
                    "field": field_name,
                    "message": f"{field_name} phải truyền Decimal, int, str hoặc None.",
                }
            ]
        )
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise InvalidEngineInputError(
            [{"row": None, "field": field_name, "message": f"{field_name} không hợp lệ."}]
        ) from exc
    if not dec.is_finite():
        raise InvalidEngineInputError(
            [{"row": None, "field": field_name, "message": f"{field_name} phải hữu hạn."}]
        )
    return dec


def _round_vnd(value: Decimal | float) -> Decimal:
    dec_val = value if isinstance(value, Decimal) else Decimal(str(value))
    return dec_val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


class FinancialHealthScorer(BaseFinancialAnalyzer[HealthScoreResult]):
    """Chấm điểm Sức khỏe Tài chính (0–100) theo tháng của `reference_date`.

    Bảng thành phần & trọng số mặc định (plan §6.5):
        | Thành phần      | Trọng số | Công thức quy đổi 0..100 |
        | :---            | :---:    | :--- |
        | `budget_pace`   | 30%      | `pace = spent_mtd / (budget * elapsed / days_in_month)`; <=1 -> 100, giảm tuyến tính về 0 tại pace=2 |
        | `runway`        | 30%      | `min(days_until_exhaustion / remaining_days_in_month, 1) * 100`; NON_POSITIVE_BALANCE -> 0 |
        | `essential_mix` | 20%      | `non_ess = chi không thiết yếu / tổng chi`; <=30% -> 100, giảm tuyến tính về 0 tại >=70% |
        | `anomaly_rate`  | 10%      | `100 * (1 - min(tỷ lệ anomaly / 0.10, 1))` |
        | `cashflow`      | 10%      | `(income_mtd - spent_mtd) / income_mtd` kẹp `[-1, 0.2]` ánh xạ tuyến tính `0..100` |

    Ví dụ tính tay đầy đủ (Q6.1):
        - Ngân sách = 4.500.000đ, `reference_date` = ngày 15 của tháng 30 ngày, `spent_mtd` = 2.700.000đ,
          `days_until_exhaustion` = 10, `remaining_days_in_month` = 16, `non_essential` = 40%,
          `anomaly_rate` = 5%, `income_mtd` = 4.500.000đ.
        - `budget_pace`: pace = 2.7tr / (4.5tr * 15/30) = 1.2 -> `100 * (2 - 1.2) = 80.0`.
        - `runway`: `min(10 / 16, 1) * 100 = 62.5`.
        - `essential_mix`: `100 * (0.70 - 0.40) / (0.70 - 0.30) = 75.0`.
        - `anomaly_rate`: `100 * (1 - 0.05 / 0.10) = 50.0`.
        - `cashflow`: `(4.5 - 2.7) / 4.5 = 0.4` -> kẹp `0.2` -> `(0.2 + 1) / 1.2 * 100 = 100.0`.
        - Tổng = `0.3*80 + 0.3*62.5 + 0.2*75 + 0.1*50 + 0.1*100 = 72.75` -> làm tròn **73** -> **WARNING**.

    Input:   Giao dịch `EXPENSE` (hàm `preprocess` tự lọc đúng tháng của `reference_date`).
    Output:  `HealthScoreResult` chứa điểm, `RiskLevel`, breakdown từng thành phần và khuyến nghị Strategy.
    """

    name: ClassVar[str] = "financial_health_scorer"
    version: ClassVar[str] = "2.0.0"

    def __init__(
        self,
        *,
        reference_date: date,
        tz: tzinfo = VN_TZ,
        monthly_budget_limit: Decimal | int | str | None = None,
        income_mtd: Decimal | int | str | None = None,
        days_until_exhaustion: int | None = None,
        remaining_days_in_month: int | None = None,
        burn_status: AnalysisStatus = AnalysisStatus.OK,
        recommended_daily_limit: Decimal | int | str = Decimal("0"),
    ) -> None:
        super().__init__(reference_date=reference_date, tz=tz)
        self._monthly_budget_limit = _coerce_optional_decimal(
            monthly_budget_limit, field_name="monthly_budget_limit"
        )
        self._income_mtd = _coerce_optional_decimal(income_mtd, field_name="income_mtd")
        rec_limit = _coerce_optional_decimal(
            recommended_daily_limit, field_name="recommended_daily_limit"
        )
        self._recommended_daily_limit: Decimal = (
            rec_limit if rec_limit is not None else Decimal("0")
        )
        _, last_day = calendar.monthrange(reference_date.year, reference_date.month)
        default_rem = max(last_day - reference_date.day + 1, 1)
        if remaining_days_in_month is not None and (
            isinstance(remaining_days_in_month, bool) or remaining_days_in_month < 1
        ):
            raise InvalidEngineInputError(
                [
                    {
                        "row": None,
                        "field": "remaining_days_in_month",
                        "message": "remaining_days_in_month phải là int >= 1.",
                    }
                ]
            )
        self._remaining_days_in_month: int = (
            remaining_days_in_month if remaining_days_in_month is not None else default_rem
        )
        self._days_in_month: int = last_day
        self._days_until_exhaustion: int | None = days_until_exhaustion
        self._burn_status: AnalysisStatus = burn_status

    def _params_dict(self) -> dict[str, Any]:
        return {
            "weights": {
                "budget_pace": WEIGHT_BUDGET_PACE,
                "runway": WEIGHT_RUNWAY,
                "essential_mix": WEIGHT_ESSENTIAL_MIX,
                "anomaly_rate": WEIGHT_ANOMALY_RATE,
                "cashflow": WEIGHT_CASHFLOW,
            },
            "safe_min_score": SAFE_MIN_SCORE,
            "warning_min_score": WARNING_MIN_SCORE,
            "pace_full_score_max": PACE_FULL_SCORE_MAX,
            "pace_zero_score_at": PACE_ZERO_SCORE_AT,
            "non_essential_ideal_max": NON_ESSENTIAL_IDEAL_MAX,
            "non_essential_zero_at": NON_ESSENTIAL_ZERO_AT,
            "anomaly_rate_zero_at": ANOMALY_RATE_ZERO_AT,
            "cashflow_min_clamp": CASHFLOW_MIN_CLAMP,
            "cashflow_max_clamp": CASHFLOW_MAX_CLAMP,
        }

    def preprocess(self, df: pd.DataFrame) -> pd.DataFrame:
        """Chỉ giữ các giao dịch phát sinh trong tháng của `reference_date` (<= `reference_date`)."""
        validation_warnings = list(self.get_validation_warnings(df))
        if df.empty:
            empty_df = df.copy()
            empty_df.attrs["validation_warnings"] = tuple(validation_warnings)
            return empty_df

        work_df = df.copy()
        local_ts = work_df["transaction_date"].dt.tz_convert(self.tz)
        local_dates = local_ts.dt.date
        month_mask = (
            (local_ts.dt.year == self.reference_date.year)
            & (local_ts.dt.month == self.reference_date.month)
            & (local_dates <= self.reference_date)
        )
        month_df = work_df.loc[month_mask].copy()

        if "category__is_essential" not in month_df.columns:
            month_df["category__is_essential"] = True
            if not month_df.empty and "missing_is_essential_assumed_true" not in validation_warnings:
                validation_warnings.append("missing_is_essential_assumed_true")
        else:
            month_df["category__is_essential"] = (
                month_df["category__is_essential"].fillna(True).astype(bool)
            )

        if "is_anomaly" not in month_df.columns:
            month_df["is_anomaly"] = False
        else:
            month_df["is_anomaly"] = month_df["is_anomaly"].fillna(False).astype(bool)

        month_df.attrs["validation_warnings"] = tuple(validation_warnings)
        return month_df

    def _collect_raw_components(
        self, df: pd.DataFrame, warnings_list: list[str]
    ) -> tuple[list[dict[str, Any]], float, float, float]:
        """Tính các thành phần khả dụng và trả kèm `(spent_mtd, essential_spent, non_essential_spent)`."""
        spent_mtd = float(df["amount"].sum()) if not df.empty else 0.0
        essential_spent = (
            float(df.loc[df["category__is_essential"], "amount"].sum()) if not df.empty else 0.0
        )
        non_essential_spent = max(spent_mtd - essential_spent, 0.0)

        items: list[dict[str, Any]] = []

        # 1. budget_pace
        if self._monthly_budget_limit is not None and self._monthly_budget_limit > Decimal("0"):
            budget_f = float(self._monthly_budget_limit)
            expected_to_date = budget_f * (self.reference_date.day / self._days_in_month)
            pace = spent_mtd / expected_to_date if expected_to_date > 0 else 0.0
            if pace <= PACE_FULL_SCORE_MAX:
                s_budget = 100.0
            elif pace >= PACE_ZERO_SCORE_AT:
                s_budget = 0.0
            else:
                s_budget = (
                    100.0
                    * (PACE_ZERO_SCORE_AT - pace)
                    / (PACE_ZERO_SCORE_AT - PACE_FULL_SCORE_MAX)
                )
            items.append(
                {
                    "name": "budget_pace",
                    "base_weight": WEIGHT_BUDGET_PACE,
                    "raw_value": round(pace, 4),
                    "score": round(s_budget, 2),
                    "description": (
                        f"Tiến độ chi MTD {int(_round_vnd(spent_mtd)):,}đ so với mức phân bổ "
                        f"ngày {self.reference_date.day}/{self._days_in_month} (pace={pace:.2f})."
                    ),
                }
            )
        else:
            if "missing_monthly_budget" not in warnings_list:
                warnings_list.append("missing_monthly_budget")

        # 2. runway
        if self._burn_status == AnalysisStatus.NON_POSITIVE_BALANCE:
            items.append(
                {
                    "name": "runway",
                    "base_weight": WEIGHT_RUNWAY,
                    "raw_value": 0.0,
                    "score": 0.0,
                    "description": "Số dư khả dụng <= 0, không đủ trụ thêm ngày nào.",
                }
            )
        elif self._burn_status == AnalysisStatus.ZERO_BURN:
            items.append(
                {
                    "name": "runway",
                    "base_weight": WEIGHT_RUNWAY,
                    "raw_value": 1.0,
                    "score": 100.0,
                    "description": "Chưa phát sinh chi tiêu biến đổi, thời gian sống của ví an toàn.",
                }
            )
        elif self._days_until_exhaustion is not None:
            ratio = self._days_until_exhaustion / max(self._remaining_days_in_month, 1)
            s_runway = min(max(ratio, 0.0), 1.0) * 100.0
            items.append(
                {
                    "name": "runway",
                    "base_weight": WEIGHT_RUNWAY,
                    "raw_value": round(ratio, 4),
                    "score": round(s_runway, 2),
                    "description": (
                        f"Ví dự kiến trụ được {self._days_until_exhaustion} ngày / "
                        f"{self._remaining_days_in_month} ngày còn lại trong tháng."
                    ),
                }
            )
        else:
            if "missing_runway_forecast" not in warnings_list:
                warnings_list.append("missing_runway_forecast")

        # 3 & 4. essential_mix & anomaly_rate (cần có giao dịch chi trong tháng)
        if not df.empty and spent_mtd > 0.0:
            non_ess_ratio = non_essential_spent / spent_mtd
            if non_ess_ratio <= NON_ESSENTIAL_IDEAL_MAX:
                s_ess = 100.0
            elif non_ess_ratio >= NON_ESSENTIAL_ZERO_AT:
                s_ess = 0.0
            else:
                s_ess = (
                    100.0
                    * (NON_ESSENTIAL_ZERO_AT - non_ess_ratio)
                    / (NON_ESSENTIAL_ZERO_AT - NON_ESSENTIAL_IDEAL_MAX)
                )
            items.append(
                {
                    "name": "essential_mix",
                    "base_weight": WEIGHT_ESSENTIAL_MIX,
                    "raw_value": round(non_ess_ratio, 4),
                    "score": round(s_ess, 2),
                    "description": f"Tỷ trọng chi không thiết yếu tháng này đạt {non_ess_ratio * 100:.1f}%.",
                }
            )

            anom_ratio = float(df["is_anomaly"].sum()) / len(df)
            s_anom = 100.0 * (1.0 - min(anom_ratio / ANOMALY_RATE_ZERO_AT, 1.0))
            items.append(
                {
                    "name": "anomaly_rate",
                    "base_weight": WEIGHT_ANOMALY_RATE,
                    "raw_value": round(anom_ratio, 4),
                    "score": round(s_anom, 2),
                    "description": (
                        f"Tỷ lệ giao dịch bất thường trong tháng là {anom_ratio * 100:.1f}% "
                        f"({int(df['is_anomaly'].sum())}/{len(df)} giao dịch)."
                    ),
                }
            )
        else:
            if "no_current_month_expenses" not in warnings_list:
                warnings_list.append("no_current_month_expenses")

        # 5. cashflow
        if self._income_mtd is not None and self._income_mtd > Decimal("0"):
            income_f = float(self._income_mtd)
            raw_cf = (income_f - spent_mtd) / income_f
            clamped_cf = min(max(raw_cf, CASHFLOW_MIN_CLAMP), CASHFLOW_MAX_CLAMP)
            s_cf = (
                (clamped_cf - CASHFLOW_MIN_CLAMP)
                / (CASHFLOW_MAX_CLAMP - CASHFLOW_MIN_CLAMP)
                * 100.0
            )
            items.append(
                {
                    "name": "cashflow",
                    "base_weight": WEIGHT_CASHFLOW,
                    "raw_value": round(raw_cf, 4),
                    "score": round(s_cf, 2),
                    "description": (
                        f"Tỷ lệ giữ lại dòng tiền tháng này đạt {raw_cf * 100:.1f}% "
                        f"(thu {int(_round_vnd(income_f)):,}đ vs chi {int(_round_vnd(spent_mtd)):,}đ)."
                    ),
                }
            )
        else:
            if "missing_monthly_income" not in warnings_list:
                warnings_list.append("missing_monthly_income")

        return items, spent_mtd, essential_spent, non_essential_spent

    def has_enough_data(self, df: pd.DataFrame) -> bool:
        """Đủ dữ liệu khi có ít nhất 1 thành phần định lượng khả dụng."""
        probe_warnings: list[str] = []
        items, _, _, _ = self._collect_raw_components(df, probe_warnings)
        return len(items) > 0

    def insufficient_result(self, df: pd.DataFrame) -> HealthScoreResult:
        """Trả kết quả `INSUFFICIENT_DATA` minh bạch khi hoàn toàn thiếu tín hiệu đầu vào."""
        warnings_list = list(self.get_validation_warnings(df))
        if "no_health_components_available" not in warnings_list:
            warnings_list.append("no_health_components_available")

        strategy: SavingStrategy = EmergencyEndOfMonthStrategy()
        rec = strategy.build_recommendation(
            safe_daily_allowance=float(self._recommended_daily_limit),
            non_essential_pct=0.0,
        )
        month_start = date(self.reference_date.year, self.reference_date.month, 1)
        meta = EngineMeta(
            engine=self.name,
            version=self.version,
            method="weighted_health_score",
            params=self._params_dict(),
            reference_date=self.reference_date,
            window_start=month_start,
            window_end=self.reference_date,
            n_input_rows=len(df),
            warnings=tuple(warnings_list),
        )
        return HealthScoreResult(
            status=AnalysisStatus.INSUFFICIENT_DATA,
            meta=meta,
            financial_health_score=0,
            risk_level=RiskLevel.WARNING,
            components=(),
            spending_structure={
                "total_spent": 0,
                "essential_spent": 0,
                "non_essential_spent": 0,
                "essential_percentage": 100.0,
                "non_essential_percentage": 0.0,
            },
            saving_recommendation=rec,
        )

    def compute(self, df: pd.DataFrame) -> HealthScoreResult:
        """Chuẩn hóa trọng số các thành phần khả dụng, tính tổng điểm 0..100 và gán SavingStrategy."""
        warnings_list = list(self.get_validation_warnings(df))
        raw_items, spent_mtd, essential_spent, non_essential_spent = self._collect_raw_components(
            df, warnings_list
        )

        # Chuẩn hóa lại trọng số nếu một số thành phần bị thiếu dữ liệu (không mặc định 100 điểm).
        total_base_weight = sum(item["base_weight"] for item in raw_items)
        components: list[HealthComponentScore] = []
        raw_total_score = 0.0
        for item in raw_items:
            norm_weight = item["base_weight"] / total_base_weight
            contribution = norm_weight * item["score"]
            raw_total_score += contribution
            components.append(
                HealthComponentScore(
                    name=str(item["name"]),
                    raw_value=float(item["raw_value"]),
                    score=float(item["score"]),
                    weight=round(norm_weight, 4),
                    weighted_contribution=round(contribution, 2),
                    description=str(item["description"]),
                )
            )

        health_score = int(
            min(
                max(
                    Decimal(str(raw_total_score)).quantize(Decimal("1"), rounding=ROUND_HALF_UP),
                    Decimal("0"),
                ),
                Decimal("100"),
            )
        )

        if health_score >= SAFE_MIN_SCORE:
            risk_level = RiskLevel.SAFE
        elif health_score >= WARNING_MIN_SCORE:
            risk_level = RiskLevel.WARNING
        else:
            risk_level = RiskLevel.HIGH_RISK_BROKE

        essential_pct = (
            round((essential_spent / spent_mtd) * 100.0, 2) if spent_mtd > 0 else 100.0
        )
        non_essential_pct = (
            round((non_essential_spent / spent_mtd) * 100.0, 2) if spent_mtd > 0 else 0.0
        )

        strategy: SavingStrategy = (
            BalancedEarlyMonthStrategy()
            if risk_level == RiskLevel.SAFE
            else EmergencyEndOfMonthStrategy()
        )
        recommendation = strategy.build_recommendation(
            safe_daily_allowance=float(self._recommended_daily_limit),
            non_essential_pct=non_essential_pct,
        )

        month_start = date(self.reference_date.year, self.reference_date.month, 1)
        meta = EngineMeta(
            engine=self.name,
            version=self.version,
            method="weighted_health_score",
            params=self._params_dict(),
            reference_date=self.reference_date,
            window_start=month_start,
            window_end=self.reference_date,
            n_input_rows=len(df),
            warnings=tuple(warnings_list),
        )
        return HealthScoreResult(
            status=AnalysisStatus.OK,
            meta=meta,
            financial_health_score=health_score,
            risk_level=risk_level,
            components=tuple(components),
            spending_structure={
                "total_spent": int(_round_vnd(spent_mtd)),
                "essential_spent": int(_round_vnd(essential_spent)),
                "non_essential_spent": int(_round_vnd(non_essential_spent)),
                "essential_percentage": essential_pct,
                "non_essential_percentage": non_essential_pct,
            },
            saving_recommendation=recommendation,
        )
