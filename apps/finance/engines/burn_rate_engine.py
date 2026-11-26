"""Engine 1: Dự báo tốc độ đốt tiền & ngày cạn ví (`BurnRateForecaster`).

- `BurnRateForecaster(BaseFinancialAnalyzer[BurnRateResult])`: phiên bản chuẩn W4.02,
  stateless, quy đổi ngày theo giờ địa phương (`VN_TZ`), tách khoản cố định (`is_fixed`),
  lấp đầy ngày 0đ đến `reference_date`, và ước lượng trực tiếp trên chuỗi chi theo ngày
  của chính người dùng (gỡ bỏ `burn_rate_huber.joblib` viết tay ở F1).
- `BurnRateAnalyzer(LegacyAnalyzer)`: lớp chuyển tiếp cũ giữ tạm cho `RiskClassifier`
  (chờ Pha 3) và `seed_data.py`; sẽ bị xóa ở Pha 4 (quyết định D4).
"""
from __future__ import annotations

import calendar
import math
from collections.abc import Set as AbstractSet
from datetime import date, timedelta, tzinfo
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, ClassVar, Dict, Final, List, Optional

import numpy as np
import pandas as pd
from sklearn.linear_model import HuberRegressor, LinearRegression

from apps.finance.engines.base_analyzer import BaseFinancialAnalyzer, LegacyAnalyzer
from apps.finance.engines.contracts import AnalysisStatus, BurnRateResult, EngineMeta, VN_TZ
from apps.finance.engines.exceptions import InvalidEngineInputError
from apps.finance.engines.model_registry import MLModelRegistry
from apps.finance.engines.preprocessing import split_fixed_variable, to_local_daily_series

DEFAULT_LOOKBACK_DAYS: Final[int] = 30
DEFAULT_MIN_DAYS_OBSERVED: Final[int] = 7
DEFAULT_MIN_ACTIVE_DAYS: Final[int] = 3
HUBER_MIN_DAYS_OBSERVED: Final[int] = 14
EWM_SPAN_DAYS: Final[int] = 7
MAX_FORECAST_HORIZON_DAYS: Final[int] = 365
TREND_PREVIEW_DAYS: Final[int] = 14


def _round_vnd(value: Decimal | float) -> Decimal:
    """Làm tròn số tiền VNĐ về đồng nguyên (ROUND_HALF_UP)."""
    dec_val = value if isinstance(value, Decimal) else Decimal(str(value))
    return dec_val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _coerce_decimal_money(value: Decimal | int | str, *, field_name: str) -> Decimal:
    """Ép tham số tiền tệ ở constructor sang Decimal; từ chối bool/float để giữ chuẩn Luật cứng #4."""
    if isinstance(value, (bool, float)):
        raise InvalidEngineInputError(
            [
                {
                    "row": None,
                    "field": field_name,
                    "message": (
                        f"{field_name} phải truyền dạng Decimal, int hoặc str (không dùng float/bool "
                        "để tránh sai số khi cộng trừ số dư ví)."
                    ),
                }
            ]
        )
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise InvalidEngineInputError(
            [
                {
                    "row": None,
                    "field": field_name,
                    "message": f"{field_name} ('{value}') không chuyển được sang Decimal.",
                }
            ]
        ) from exc
    if not dec.is_finite():
        raise InvalidEngineInputError(
            [
                {
                    "row": None,
                    "field": field_name,
                    "message": f"{field_name} phải là số hữu hạn.",
                }
            ]
        )
    return dec


class BurnRateForecaster(BaseFinancialAnalyzer[BurnRateResult]):
    """Dự báo tốc độ đốt tiền biến đổi, ngày cạn ví và hạn mức chi/ngày khuyến nghị.

    Vì sao thiết kế lại:
        1. `burn_rate_huber.joblib` cũ thực chất là trọng số cố định `[0.45, 0.55]` (F1),
           không có script train và không học từ dữ liệu thật của sinh viên.
        2. Code cũ cắt ngày theo UTC (F4), `resample` không phủ ngày 0đ tới `reference_date` (G5),
           trộn tiền phòng KTX vào chi sinh hoạt (G7), và 1 giao dịch vẫn dự báo ngày cạn ví (G6).
    Input:
        - `records`: danh sách/DataFrame giao dịch `EXPENSE` qua Template Method `analyze()`.
        - Constructor: `reference_date`, `tz`, `current_balance`, `pending_fixed_bills`,
          `fixed_category_ids`, `lookback_days`, `safety_buffer`, `min_days_observed`, `min_active_days`.
    Output:
        `BurnRateResult` bất biến, tự serialize VNĐ nguyên qua `.to_dict()`.
    Giới hạn:
        - Không bắt được tính mùa vụ (ví dụ dịp Tết, đóng học phí đầu kỳ) từ cửa sổ 30 ngày.
        - Với kiểu chi cách ngày đều đặn (50k/0đ xen kẽ), Huber cho giá trị thấp hơn trung bình
          khoảng 10% (F7: ~22.583 so với 25.000).
    """

    name: ClassVar[str] = "burn_rate_forecaster"
    version: ClassVar[str] = "2.0.0"

    def __init__(
        self,
        *,
        reference_date: date,
        tz: tzinfo = VN_TZ,
        current_balance: Decimal | int | str,
        pending_fixed_bills: Decimal | int | str = Decimal("0"),
        fixed_category_ids: AbstractSet[str] = frozenset(),
        lookback_days: int = DEFAULT_LOOKBACK_DAYS,
        safety_buffer: Decimal | int | str = Decimal("0"),
        min_days_observed: int = DEFAULT_MIN_DAYS_OBSERVED,
        min_active_days: int = DEFAULT_MIN_ACTIVE_DAYS,
    ) -> None:
        super().__init__(reference_date=reference_date, tz=tz)

        errors: list[dict[str, Any]] = []
        if isinstance(lookback_days, bool) or not isinstance(lookback_days, int) or lookback_days < 1:
            errors.append(
                {
                    "row": None,
                    "field": "lookback_days",
                    "message": "lookback_days phải là số nguyên >= 1.",
                }
            )
        if (
            isinstance(min_days_observed, bool)
            or not isinstance(min_days_observed, int)
            or min_days_observed < 1
        ):
            errors.append(
                {
                    "row": None,
                    "field": "min_days_observed",
                    "message": "min_days_observed phải là số nguyên >= 1.",
                }
            )
        if (
            isinstance(min_active_days, bool)
            or not isinstance(min_active_days, int)
            or min_active_days < 1
        ):
            errors.append(
                {
                    "row": None,
                    "field": "min_active_days",
                    "message": "min_active_days phải là số nguyên >= 1.",
                }
            )
        if errors:
            raise InvalidEngineInputError(errors)

        self._current_balance: Decimal = _coerce_decimal_money(
            current_balance, field_name="current_balance"
        )
        self._pending_fixed_bills: Decimal = _coerce_decimal_money(
            pending_fixed_bills, field_name="pending_fixed_bills"
        )
        self._safety_buffer: Decimal = _coerce_decimal_money(
            safety_buffer, field_name="safety_buffer"
        )

        money_errors: list[dict[str, Any]] = []
        if self._pending_fixed_bills < Decimal("0"):
            money_errors.append(
                {
                    "row": None,
                    "field": "pending_fixed_bills",
                    "message": "pending_fixed_bills không được âm.",
                }
            )
        if self._safety_buffer < Decimal("0"):
            money_errors.append(
                {
                    "row": None,
                    "field": "safety_buffer",
                    "message": "safety_buffer không được âm.",
                }
            )
        if money_errors:
            raise InvalidEngineInputError(money_errors)

        self._fixed_category_ids: frozenset[str] = frozenset(
            str(cid).strip()
            for cid in fixed_category_ids
            if cid is not None and str(cid).strip()
        )
        self._lookback_days: int = lookback_days
        self._min_days_observed: int = min_days_observed
        self._min_active_days: int = min_active_days
        # Trừ hóa đơn định kỳ đang chờ bằng Decimal để giữ chính xác số dư khả dụng.
        self._available_balance: Decimal = self._current_balance - self._pending_fixed_bills

    def _remaining_days_in_month(self) -> int:
        _, last_day = calendar.monthrange(self.reference_date.year, self.reference_date.month)
        return max(last_day - self.reference_date.day + 1, 1)

    def _month_end_date(self) -> date:
        _, last_day = calendar.monthrange(self.reference_date.year, self.reference_date.month)
        return date(self.reference_date.year, self.reference_date.month, last_day)

    def _recommended_daily_limit(self, remaining_days_in_month: int) -> Decimal:
        if self._available_balance <= Decimal("0"):
            return Decimal("0")
        usable_balance = max(self._available_balance - self._safety_buffer, Decimal("0"))
        return _round_vnd(usable_balance / Decimal(remaining_days_in_month))

    def _params_dict(self) -> dict[str, Any]:
        return {
            "lookback_days": self._lookback_days,
            "min_days_observed": self._min_days_observed,
            "min_active_days": self._min_active_days,
            "huber_min_days": HUBER_MIN_DAYS_OBSERVED,
            "ewm_span": EWM_SPAN_DAYS,
            "max_forecast_horizon_days": MAX_FORECAST_HORIZON_DAYS,
            "safety_buffer": int(_round_vnd(self._safety_buffer)),
            "n_fixed_categories": len(self._fixed_category_ids),
        }

    def preprocess(self, df: pd.DataFrame) -> pd.DataFrame:
        """Lọc giao dịch trong cửa sổ `[max(earliest, ref - lookback + 1), reference_date]`."""
        validation_warnings = self.get_validation_warnings(df)
        if df.empty:
            empty_df = df.copy()
            empty_df.attrs["validation_warnings"] = validation_warnings
            empty_df.attrs["effective_start"] = None
            empty_df.attrs["effective_end"] = None
            empty_df.attrs["days_observed"] = 0
            return empty_df

        work_df = df.copy()
        local_ts = work_df["transaction_date"].dt.tz_convert(self.tz)
        local_dates = local_ts.dt.date

        # Không sử dụng giao dịch phát sinh sau `reference_date` (tránh rò rỉ tương lai khi backtest).
        not_future_mask = local_dates <= self.reference_date
        work_df = work_df.loc[not_future_mask].copy()
        if work_df.empty:
            work_df.attrs["validation_warnings"] = validation_warnings
            work_df.attrs["effective_start"] = None
            work_df.attrs["effective_end"] = None
            work_df.attrs["days_observed"] = 0
            return work_df

        local_dates_valid = work_df["transaction_date"].dt.tz_convert(self.tz).dt.date
        earliest_history_date = min(local_dates_valid)
        window_bound = self.reference_date - timedelta(days=self._lookback_days - 1)
        effective_start = max(earliest_history_date, window_bound)
        days_observed = (self.reference_date - effective_start).days + 1

        in_window_mask = local_dates_valid >= effective_start
        window_df = work_df.loc[in_window_mask].copy()

        # Đánh dấu sẵn cột is_fixed theo fixed_category_ids để split_fixed_variable đồng nhất.
        existing_fixed = (
            window_df["is_fixed"].fillna(False).astype(bool)
            if "is_fixed" in window_df.columns
            else pd.Series(False, index=window_df.index, dtype=bool)
        )
        if self._fixed_category_ids and "category_id" in window_df.columns:
            cat_fixed = window_df["category_id"].astype(str).str.strip().isin(
                self._fixed_category_ids
            )
            window_df["is_fixed"] = existing_fixed | cat_fixed
        else:
            window_df["is_fixed"] = existing_fixed

        window_df.attrs["validation_warnings"] = validation_warnings
        window_df.attrs["effective_start"] = effective_start
        window_df.attrs["effective_end"] = self.reference_date
        window_df.attrs["days_observed"] = days_observed
        return window_df

    def _build_daily_variable_and_fixed(
        self, df: pd.DataFrame
    ) -> tuple[pd.Series, Decimal, int, int, date | None, date | None]:
        """Tách cố định/biến đổi và dựng chuỗi chi tiêu biến đổi hằng ngày trong cửa sổ."""
        days_observed = int(df.attrs.get("days_observed", 0))
        effective_start: date | None = df.attrs.get("effective_start")
        effective_end: date | None = df.attrs.get("effective_end")

        if days_observed == 0 or effective_start is None or effective_end is None:
            empty_series = pd.Series(dtype="float64")
            return empty_series, Decimal("0"), 0, 0, None, None

        fixed_df, variable_df = split_fixed_variable(df, self._fixed_category_ids)
        fixed_total = (
            _round_vnd(float(fixed_df["amount"].sum()))
            if not fixed_df.empty
            else Decimal("0")
        )
        daily_series = to_local_daily_series(
            variable_df,
            tz=self.tz,
            start=effective_start,
            end=effective_end,
            value_col="amount",
        )
        active_days = int((daily_series > 0.0).sum())
        return (
            daily_series,
            fixed_total,
            days_observed,
            active_days,
            effective_start,
            effective_end,
        )

    def has_enough_data(self, df: pd.DataFrame) -> bool:
        """Kiểm tra đủ ngưỡng ngày quan sát & ngày có chi tiêu biến đổi trước khi dự báo."""
        # Số dư khả dụng <= 0 luôn trả trạng thái NON_POSITIVE_BALANCE ngay ở compute().
        if self._available_balance <= Decimal("0"):
            return True

        (
            _,
            _,
            days_observed,
            active_days,
            _,
            _,
        ) = self._build_daily_variable_and_fixed(df)
        if days_observed < self._min_days_observed:
            return False
        # Đủ ngày quan sát từ lịch sử (vd chỉ có hóa đơn cố định) nhưng không chi biến đổi -> ZERO_BURN.
        if active_days == 0:
            return True
        return active_days >= self._min_active_days

    def insufficient_result(self, df: pd.DataFrame) -> BurnRateResult:
        """Trả kết quả INSUFFICIENT_DATA minh bạch khi lịch sử quá ngắn; vẫn giữ hạn mức theo số dư."""
        remaining_days = self._remaining_days_in_month()
        recommended_limit = self._recommended_daily_limit(remaining_days)
        (
            _,
            fixed_total,
            days_observed,
            active_days,
            window_start,
            window_end,
        ) = self._build_daily_variable_and_fixed(df)

        meta = EngineMeta(
            engine=self.name,
            version=self.version,
            method="insufficient_data",
            params=self._params_dict(),
            reference_date=self.reference_date,
            window_start=window_start,
            window_end=window_end,
            n_input_rows=len(df),
            warnings=self.get_validation_warnings(df),
        )
        assumptions = (
            f"Cần tối thiểu {self._min_days_observed} ngày quan sát và "
            f"{self._min_active_days} ngày có chi tiêu biến đổi để dự báo ngày cạn ví "
            f"(hiện có {days_observed} ngày quan sát, {active_days} ngày chi biến đổi).",
            f"Hạn mức {int(recommended_limit):,}đ/ngày vẫn được tính từ số dư khả dụng "
            f"{int(_round_vnd(self._available_balance)):,}đ chia đều cho {remaining_days} ngày còn lại trong tháng.",
        )
        return BurnRateResult(
            status=AnalysisStatus.INSUFFICIENT_DATA,
            meta=meta,
            current_balance=_round_vnd(self._current_balance),
            pending_fixed_bills=_round_vnd(self._pending_fixed_bills),
            available_balance=_round_vnd(self._available_balance),
            days_observed=days_observed,
            active_spending_days=active_days,
            daily_burn_rate=Decimal("0"),
            fixed_costs_in_window=fixed_total,
            method_comparison={
                "mean_baseline": Decimal("0"),
                "ewm_baseline": Decimal("0"),
                "huber_daily_trend": Decimal("0"),
                "linear_daily_trend": Decimal("0"),
            },
            days_until_exhaustion=None,
            predicted_exhaustion_date=None,
            remaining_days_in_month=remaining_days,
            recommended_daily_limit=recommended_limit,
            is_burn_rate_critical=False,
            daily_trend=(),
            assumptions=assumptions,
        )

    def _estimate_methods(
        self, daily_series: pd.Series
    ) -> tuple[float, float, float, float, bool]:
        """Tính 4 ước lượng burn rate trên chuỗi chi biến đổi theo ngày."""
        if daily_series.empty:
            return 0.0, 0.0, 0.0, 0.0, False

        y = daily_series.to_numpy(dtype=float)
        mean_val = float(np.mean(y))
        ewm_val = float(daily_series.ewm(span=EWM_SPAN_DAYS, adjust=False).mean().iloc[-1])

        if len(y) < 2:
            return mean_val, ewm_val, mean_val, mean_val, False

        X = np.arange(len(y), dtype=float).reshape(-1, 1)
        X_last = np.array([[float(len(y) - 1)]], dtype=float)

        lin_model = LinearRegression().fit(X, y)
        linear_val = max(float(lin_model.predict(X_last)[0]), 0.0)

        huber_failed = False
        try:
            huber_model = HuberRegressor(max_iter=200).fit(X, y)
            raw_huber = float(huber_model.predict(X_last)[0])
        except Exception:
            raw_huber = math.nan

        if not math.isfinite(raw_huber) or (raw_huber <= 0.0 and mean_val > 0.0):
            huber_failed = True
            huber_val = 0.0
        else:
            huber_val = max(raw_huber, 0.0)

        return mean_val, ewm_val, huber_val, linear_val, huber_failed

    def compute(self, df: pd.DataFrame) -> BurnRateResult:
        """Tính tốc độ đốt tiền biến đổi và dự báo ngày cạn ví từ chuỗi ngày đã làm sạch.

        Vì sao fit Huber trên chuỗi **theo ngày** (KHÔNG fit trên chuỗi lũy kế):
            Một ngày chi đột biến (spike 1.500.000đ) trên chuỗi ngày trở thành một *bậc thang*
            trên chuỗi lũy kế, làm mọi điểm sau đó bị dịch lên cùng một mức nên Huber không còn
            coi đó là ngoại lai (đã kiểm chứng F6: chuỗi lũy kế cho ~121.995đ/ngày, còn chuỗi
            theo ngày cho ~50.000đ/ngày đúng với mức sinh hoạt điển hình).

        Công thức 4 phương pháp (trên chuỗi chi biến đổi theo ngày y_0, ..., y_{T-1}):
            1. `mean_baseline`: `mean(y)` — trung bình cộng đơn giản toàn cửa sổ (mặc định khi
               7 <= `days_observed` < 14).
            2. `ewm_baseline`: `s_{T-1}` với `s_t = alpha * y_t + (1 - alpha) * s_{t-1}`,
               `alpha = 2 / (7 + 1) = 0.25` (ưu tiên những ngày gần `reference_date`).
            3. `huber_daily_trend`: fit `HuberRegressor` (`epsilon = 1.35`) trên `(t, y_t)` rồi
               dự báo tại `t = T - 1` (mặc định khi `days_observed` >= 14; nếu ra âm/NaN khi
               vẫn có chi tiêu thì rơi về `mean_baseline` + warning `"huber_fallback_to_mean"`).
            4. `linear_daily_trend`: hồi quy bình phương tối thiểu OLS trên `(t, y_t)` để đối chiếu.

        Quy tắc gán `status` (bảng biên §5.5):
            - `available_balance <= 0` -> `NON_POSITIVE_BALANCE`, ngày cạn = `reference_date`, limit = 0.
            - `daily_burn_rate <= 0` -> `ZERO_BURN`, ngày cạn = `None`.
            - `days_until_exhaustion = floor(available_balance / daily_burn_rate) > 365`
              -> `OK` + warning `"beyond_horizon"`, ngày cạn = `None`.
            - Còn lại -> `OK`, `predicted_exhaustion_date = reference_date + days_until_exhaustion`.
        """
        warnings_list = list(self.get_validation_warnings(df))
        remaining_days = self._remaining_days_in_month()
        recommended_limit = self._recommended_daily_limit(remaining_days)

        (
            daily_series,
            fixed_total,
            days_observed,
            active_days,
            window_start,
            window_end,
        ) = self._build_daily_variable_and_fixed(df)

        mean_val, ewm_val, huber_val, linear_val, huber_failed = self._estimate_methods(
            daily_series
        )

        # Chọn phương pháp chính theo ngưỡng số ngày quan sát thực tế.
        if self._available_balance <= Decimal("0"):
            chosen_method = (
                "huber_daily_trend"
                if days_observed >= HUBER_MIN_DAYS_OBSERVED and not huber_failed
                else "mean_baseline"
            )
            chosen_raw = huber_val if chosen_method == "huber_daily_trend" else mean_val
        elif active_days == 0 or mean_val <= 0.0:
            chosen_method = "mean_baseline"
            chosen_raw = 0.0
        elif days_observed >= HUBER_MIN_DAYS_OBSERVED:
            if huber_failed:
                chosen_method = "mean_baseline"
                chosen_raw = mean_val
                if "huber_fallback_to_mean" not in warnings_list:
                    warnings_list.append("huber_fallback_to_mean")
            else:
                chosen_method = "huber_daily_trend"
                chosen_raw = huber_val
        else:
            chosen_method = "mean_baseline"
            chosen_raw = mean_val

        daily_burn_dec = _round_vnd(max(chosen_raw, 0.0))
        method_comparison = {
            "mean_baseline": _round_vnd(max(mean_val, 0.0)),
            "ewm_baseline": _round_vnd(max(ewm_val, 0.0)),
            "huber_daily_trend": _round_vnd(
                max(mean_val if huber_failed else huber_val, 0.0)
            ),
            "linear_daily_trend": _round_vnd(max(linear_val, 0.0)),
        }

        if self._available_balance <= Decimal("0"):
            status = AnalysisStatus.NON_POSITIVE_BALANCE
            days_until_exhaustion: int | None = 0
            predicted_exhaustion_date: date | None = self.reference_date
            recommended_limit = Decimal("0")
            is_critical = True
        elif daily_burn_dec <= Decimal("0"):
            status = AnalysisStatus.ZERO_BURN
            days_until_exhaustion = None
            predicted_exhaustion_date = None
            is_critical = False
        else:
            status = AnalysisStatus.OK
            # Chia nguyên (floor) trên Decimal để đảm bảo thận trọng, không hứa dư ngày sống của ví.
            days_until_exhaustion = int(self._available_balance // daily_burn_dec)
            if days_until_exhaustion > MAX_FORECAST_HORIZON_DAYS:
                if "beyond_horizon" not in warnings_list:
                    warnings_list.append("beyond_horizon")
                predicted_exhaustion_date = None
                is_critical = False
            else:
                predicted_exhaustion_date = self.reference_date + timedelta(
                    days=days_until_exhaustion
                )
                is_critical = predicted_exhaustion_date < self._month_end_date()

        daily_trend: tuple[dict[str, Any], ...] = ()
        if not daily_series.empty:
            ewm_series = daily_series.ewm(span=EWM_SPAN_DAYS, adjust=False).mean()
            tail_idx = daily_series.index[-TREND_PREVIEW_DAYS:]
            daily_trend = tuple(
                {
                    "date": ts.date().isoformat(),
                    "daily_variable": int(_round_vnd(float(daily_series.loc[ts]))),
                    "ewm_7": int(_round_vnd(float(ewm_series.loc[ts]))),
                }
                for ts in tail_idx
            )

        assumptions = (
            f"Chuỗi ngày tính theo múi giờ Việt Nam, đã tách {int(fixed_total):,}đ chi cố định "
            f"và trừ {int(_round_vnd(self._pending_fixed_bills)):,}đ hóa đơn đang chờ vào số dư khả dụng.",
            f"Phương pháp '{chosen_method}' đo tốc độ chi sinh hoạt điển hình trên {days_observed} ngày quan sát "
            f"(khoản mua lớn đột biến do bộ phát hiện bất thường cảnh báo riêng).",
        )

        meta = EngineMeta(
            engine=self.name,
            version=self.version,
            method=chosen_method,
            params=self._params_dict(),
            reference_date=self.reference_date,
            window_start=window_start,
            window_end=window_end,
            n_input_rows=len(df),
            warnings=tuple(warnings_list),
        )
        return BurnRateResult(
            status=status,
            meta=meta,
            current_balance=_round_vnd(self._current_balance),
            pending_fixed_bills=_round_vnd(self._pending_fixed_bills),
            available_balance=_round_vnd(self._available_balance),
            days_observed=days_observed,
            active_spending_days=active_days,
            daily_burn_rate=daily_burn_dec,
            fixed_costs_in_window=fixed_total,
            method_comparison=method_comparison,
            days_until_exhaustion=days_until_exhaustion,
            predicted_exhaustion_date=predicted_exhaustion_date,
            remaining_days_in_month=remaining_days,
            recommended_daily_limit=recommended_limit,
            is_burn_rate_critical=is_critical,
            daily_trend=daily_trend,
            assumptions=assumptions,
        )


class BurnRateAnalyzer(LegacyAnalyzer):
    """Lớp cũ giữ tạm trong Pha 2–3 để không phá vỡ `RiskClassifier` và `seed_data.py`.

    Sẽ được gỡ ở Pha 4 (quyết định D4) sau khi hoàn tất viết lại Pha 3.
    """

    def __init__(
        self,
        raw_transactions: List[Dict[str, Any]],
        current_balance: Decimal | float,
        reference_date: Optional[date] = None,
        safety_threshold: float = 50000.0,
    ):
        super().__init__(raw_transactions)
        self._current_balance: float = float(current_balance)
        self._reference_date: date = reference_date or date.today()
        self._safety_threshold: float = float(safety_threshold)
        self._daily_burn_rate: float = 0.0
        self._daily_series: pd.DataFrame = pd.DataFrame()

    @property
    def daily_burn_rate(self) -> float:
        """Read-only property trả về tốc độ tiêu tiền trung bình/ngày đã suy luận."""
        return round(self._daily_burn_rate, 2)

    @property
    def safety_threshold(self) -> float:
        """Read-only property trả về ngưỡng an toàn tối thiểu/ngày."""
        return round(self._safety_threshold, 2)

    def preprocess(self) -> pd.DataFrame:
        """Chuẩn hóa danh sách giao dịch sang chuỗi thời gian theo ngày (interface cũ)."""
        if not self._raw_data:
            self._dataframe = pd.DataFrame(
                columns=["transaction_date", "amount", "rolling_7d_avg"]
            )
            self._is_preprocessed = True
            return self._dataframe

        df = pd.DataFrame(self._raw_data)
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0.0)
        df["transaction_date"] = pd.to_datetime(
            df["transaction_date"], utc=True
        ).dt.tz_localize(None)

        daily_df = (
            df.set_index("transaction_date")[["amount"]]
            .resample("D")
            .sum()
            .fillna(0.0)
        )
        daily_df["rolling_7d_avg"] = (
            daily_df["amount"].rolling(window=7, min_periods=1).mean()
        )
        daily_df["cumulative_spent"] = daily_df["amount"].cumsum()

        self._daily_series = daily_df
        self._dataframe = daily_df.reset_index()
        self._is_preprocessed = True
        return self._dataframe

    def _calculate_remaining_days_in_month(self) -> int:
        _, last_day = calendar.monthrange(
            self._reference_date.year, self._reference_date.month
        )
        remaining = last_day - self._reference_date.day + 1
        return max(remaining, 1)

    def execute_analysis(self) -> Dict[str, Any]:
        """Suy luận interface cũ qua `burn_rate_huber` (tạm giữ cho `RiskClassifier`)."""
        remaining_days_in_month = self._calculate_remaining_days_in_month()
        safe_daily_allowance = round(
            max(self._current_balance, 0.0) / remaining_days_in_month, 2
        )

        if self._daily_series.empty or self._current_balance <= 0:
            exhaustion_date = (
                self._reference_date.isoformat()
                if self._current_balance <= 0
                else None
            )
            self._daily_burn_rate = 0.0
            return {
                "current_balance": round(self._current_balance, 2),
                "daily_burn_rate": 0.0,
                "average_daily_burn": 0.0,
                "rolling_7d_burn_rate": 0.0,
                "regression_daily_slope": 0.0,
                "effective_daily_burn": 0.0,
                "days_until_exhaustion": 0 if self._current_balance <= 0 else None,
                "predicted_exhaustion_date": exhaustion_date,
                "safe_daily_allowance": safe_daily_allowance,
                "recommended_daily_limit": safe_daily_allowance,
                "remaining_days_in_month": remaining_days_in_month,
                "is_burn_rate_critical": self._current_balance <= 0,
                "daily_trend": [],
            }

        avg_daily_burn = float(self._daily_series["amount"].mean())
        rolling_7d_burn = float(self._daily_series["rolling_7d_avg"].iloc[-1])

        huber_model = MLModelRegistry.get_instance().get_model("burn_rate_huber")
        feature_vector = np.array([[avg_daily_burn, rolling_7d_burn]], dtype=float)
        predicted_burn = float(max(huber_model.predict(feature_vector)[0], 0.0))

        effective_daily_burn = (
            predicted_burn if predicted_burn > 0 else avg_daily_burn
        )
        self._daily_burn_rate = effective_daily_burn

        if effective_daily_burn > 0:
            days_left = int(np.floor(self._current_balance / effective_daily_burn))
            predicted_date = (
                self._reference_date + timedelta(days=days_left)
            ).isoformat()
            is_critical = days_left < remaining_days_in_month
        else:
            days_left = None
            predicted_date = None
            is_critical = False

        recent_df = self._daily_series.tail(14).reset_index()
        daily_trend = [
            {
                "date": row["transaction_date"].strftime("%Y-%m-%d"),
                "daily_spent": round(float(row["amount"]), 2),
                "rolling_7d_avg": round(float(row["rolling_7d_avg"]), 2),
            }
            for _, row in recent_df.iterrows()
        ]

        return {
            "current_balance": round(self._current_balance, 2),
            "daily_burn_rate": round(effective_daily_burn, 2),
            "average_daily_burn": round(avg_daily_burn, 2),
            "rolling_7d_burn_rate": round(rolling_7d_burn, 2),
            "regression_daily_slope": round(predicted_burn, 2),
            "effective_daily_burn": round(effective_daily_burn, 2),
            "days_until_exhaustion": days_left,
            "predicted_exhaustion_date": predicted_date,
            "safe_daily_allowance": safe_daily_allowance,
            "recommended_daily_limit": safe_daily_allowance,
            "remaining_days_in_month": remaining_days_in_month,
            "is_burn_rate_critical": is_critical,
            "daily_trend": daily_trend,
        }


# Alias cũ tạm giữ trong lúc chuyển dần sang tên chuẩn ở Pha 4.
BurnRatePredictor = BurnRateAnalyzer
