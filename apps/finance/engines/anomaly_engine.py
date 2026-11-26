"""Engine 2: Phát hiện chi tiêu bất thường theo nhóm danh mục (`SpendingAnomalyDetector`).

Thiết kế chuẩn W4.03 (sửa G2, G8, F5, F8, F9):
- Gỡ bỏ `IsolationForest` 1 chiều khỏi luồng mặc định (vì không thêm thông tin ngoài IQR và từng gắn cờ khoản 5.000đ).
- So sánh theo từng `(user, category)` khi nhóm có >= 8 mẫu; ngược lại dự phòng sang toàn bộ chi biến đổi của user nếu >= 20 mẫu (`comparison_group="user_all"`); ít hơn nữa thì trả `INSUFFICIENT_DATA`.
- Tách bỏ giao dịch cố định (`is_fixed`) trước khi xét.
- Dùng Robust (Modified) Z-Score (Iglewicz & Hoaglin 1993) kết hợp rào trên Tukey IQR và ngưỡng sàn `min_amount = 100.000đ`; chỉ xét đuôi trên.
- Tính toán hoàn toàn bằng vector hóa Pandas/NumPy (`groupby().transform()`), không vòng lặp tính toán.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence, Set as AbstractSet
from datetime import date, tzinfo
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, ClassVar, Final

import numpy as np
import pandas as pd

from apps.finance.engines.base_analyzer import BaseFinancialAnalyzer
from apps.finance.engines.contracts import (
    AnalysisStatus,
    AnomalyCandidateEvaluation,
    AnomalyFinding,
    AnomalyGroupStats,
    AnomalyResult,
    EngineMeta,
    VN_TZ,
)
from apps.finance.engines.exceptions import InvalidEngineInputError
from apps.finance.engines.preprocessing import split_fixed_variable
from apps.finance.engines.validation import validate_transactions

MODIFIED_Z_SCALE: Final[float] = 0.6745
DEFAULT_Z_THRESHOLD: Final[float] = 3.5
DEFAULT_IQR_MULTIPLIER: Final[float] = 1.5
DEFAULT_MIN_ANOMALY_AMOUNT: Final[Decimal] = Decimal("100000")
DEFAULT_MIN_GROUP_SIZE: Final[int] = 8
DEFAULT_MIN_USER_FALLBACK_SIZE: Final[int] = 20
DEFAULT_MAD_ZERO_MEDIAN_MULTIPLE: Final[float] = 3.0


def _round_vnd(value: Decimal | float) -> Decimal:
    """Làm tròn số tiền VNĐ về đồng nguyên (ROUND_HALF_UP)."""
    dec_val = value if isinstance(value, Decimal) else Decimal(str(value))
    return dec_val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _format_vnd(value: Decimal | float) -> str:
    return f"{int(_round_vnd(value)):,}đ"


class SpendingAnomalyDetector(BaseFinancialAnalyzer[AnomalyResult]):
    """Phát hiện giao dịch chi tiêu biến đổi tăng đột biến theo phân phối từng danh mục.

    Vì sao dùng Robust Z-Score kết hợp IQR:
        - Z-score cổ điển (`mean/std`) bị chính các khoản bất thường kéo lệch (*masking*, F8)
          và với `np.std(..., ddof=0)` luôn bị chặn trên ở `sqrt(n - 1)` (F5: n <= 7 không bao giờ vượt 2.5).
        - Công thức Modified Z-Score (Iglewicz & Hoaglin, 1993):
          `M = 0.6745 * (x - median) / MAD`.
          Hằng `0.6745` là phân vị 75% của phân phối chuẩn tắc (`Phi^{-1}(0.75)`), làm `MAD / 0.6745`
          xấp xỉ độ lệch chuẩn `sigma` khi dữ liệu tuân theo phân phối chuẩn; ngưỡng `3.5` là khuyến nghị chuẩn.
        - Cần ĐỒNG THỜI `M >= 3.5` VÀ `x > Q3 + 1.5 * IQR` VÀ `x >= min_amount (100.000đ)` để hai phép
          kiểm định độc lập xác nhận lẫn nhau, tránh làm phiền sinh viên vì các khoản nhỏ (vd 60k so với 10k).
        - Khi `MAD == 0` (hơn nửa nhóm cùng một mức giá, vd 40.000đ), KHÔNG chia cho 0 và KHÔNG thay bằng
          `meanAD` (F9 vì ngoại lai kéo meanAD lên); dùng luật dự phòng:
          `x > Q3 + 1.5 * IQR` VÀ `x >= 3 * median` VÀ `x >= min_amount`, ghi warning `"mad_zero_fallback"`.

    Input:   Danh sách giao dịch `EXPENSE` qua `analyze()`, hoặc `(history, candidate)` qua `evaluate_candidate()`.
    Output:  `AnomalyResult` (bất biến), kèm `groups` và danh sách `anomalies` có `reason` tiếng Việt.
    Giới hạn: Không gắn cờ khoản cố định (`is_fixed`); chỉ xét đuôi trên; chưa xét khung giờ hay tần suất.
    """

    name: ClassVar[str] = "spending_anomaly_detector"
    version: ClassVar[str] = "2.0.0"

    def __init__(
        self,
        *,
        reference_date: date,
        tz: tzinfo = VN_TZ,
        fixed_category_ids: AbstractSet[str] = frozenset(),
        z_threshold: float = DEFAULT_Z_THRESHOLD,
        iqr_k: float = DEFAULT_IQR_MULTIPLIER,
        min_amount: Decimal | int | str = DEFAULT_MIN_ANOMALY_AMOUNT,
        min_group_size: int = DEFAULT_MIN_GROUP_SIZE,
        min_user_fallback_size: int = DEFAULT_MIN_USER_FALLBACK_SIZE,
        median_multiple: float = DEFAULT_MAD_ZERO_MEDIAN_MULTIPLE,
    ) -> None:
        super().__init__(reference_date=reference_date, tz=tz)

        errors: list[dict[str, Any]] = []
        if isinstance(z_threshold, bool) or z_threshold <= 0:
            errors.append({"row": None, "field": "z_threshold", "message": "z_threshold phải > 0."})
        if isinstance(iqr_k, bool) or iqr_k < 0:
            errors.append({"row": None, "field": "iqr_k", "message": "iqr_k phải >= 0."})
        if (
            isinstance(min_group_size, bool)
            or not isinstance(min_group_size, int)
            or min_group_size < 1
        ):
            errors.append(
                {"row": None, "field": "min_group_size", "message": "min_group_size phải là int >= 1."}
            )
        if (
            isinstance(min_user_fallback_size, bool)
            or not isinstance(min_user_fallback_size, int)
            or min_user_fallback_size < 1
        ):
            errors.append(
                {
                    "row": None,
                    "field": "min_user_fallback_size",
                    "message": "min_user_fallback_size phải là int >= 1.",
                }
            )
        if isinstance(median_multiple, bool) or median_multiple <= 0:
            errors.append(
                {"row": None, "field": "median_multiple", "message": "median_multiple phải > 0."}
            )
        if isinstance(min_amount, (bool, float)):
            errors.append(
                {
                    "row": None,
                    "field": "min_amount",
                    "message": "min_amount phải truyền Decimal, int hoặc str.",
                }
            )
        if errors:
            raise InvalidEngineInputError(errors)

        try:
            min_amount_dec = (
                min_amount if isinstance(min_amount, Decimal) else Decimal(str(min_amount))
            )
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise InvalidEngineInputError(
                [{"row": None, "field": "min_amount", "message": "min_amount không hợp lệ."}]
            ) from exc

        if not min_amount_dec.is_finite() or min_amount_dec < Decimal("0"):
            raise InvalidEngineInputError(
                [{"row": None, "field": "min_amount", "message": "min_amount phải >= 0."}]
            )

        self._fixed_category_ids: frozenset[str] = frozenset(
            str(cid).strip()
            for cid in fixed_category_ids
            if cid is not None and str(cid).strip()
        )
        self._z_threshold: float = float(z_threshold)
        self._iqr_k: float = float(iqr_k)
        self._min_amount: Decimal = _round_vnd(min_amount_dec)
        self._min_group_size: int = min_group_size
        self._min_user_fallback_size: int = min_user_fallback_size
        self._median_multiple: float = float(median_multiple)

    def _params_dict(self) -> dict[str, Any]:
        return {
            "z_threshold": self._z_threshold,
            "iqr_k": self._iqr_k,
            "min_amount": int(self._min_amount),
            "min_group_size": self._min_group_size,
            "min_user_fallback_size": self._min_user_fallback_size,
            "median_multiple": self._median_multiple,
            "modified_z_scale": MODIFIED_Z_SCALE,
            "n_fixed_categories": len(self._fixed_category_ids),
        }

    def preprocess(self, df: pd.DataFrame) -> pd.DataFrame:
        """Chuẩn hóa cột danh mục, loại giao dịch tương lai và tách bỏ chi cố định (`is_fixed`)."""
        validation_warnings = self.get_validation_warnings(df)
        if df.empty:
            empty_df = df.copy()
            if "category_id" not in empty_df.columns:
                empty_df["category_id"] = pd.Series(dtype="object")
            if "category__name" not in empty_df.columns:
                empty_df["category__name"] = pd.Series(dtype="object")
            empty_df.attrs["validation_warnings"] = validation_warnings
            return empty_df

        work_df = df.copy()
        local_dates = work_df["transaction_date"].dt.tz_convert(self.tz).dt.date
        work_df = work_df.loc[local_dates <= self.reference_date].copy()

        _, variable_df = split_fixed_variable(work_df, self._fixed_category_ids)
        if "category_id" not in variable_df.columns:
            variable_df["category_id"] = "UNCATEGORIZED"
        else:
            variable_df["category_id"] = (
                variable_df["category_id"]
                .fillna("UNCATEGORIZED")
                .astype(str)
                .str.strip()
                .replace("", "UNCATEGORIZED")
            )

        if "category__name" not in variable_df.columns:
            variable_df["category__name"] = variable_df["category_id"]
        else:
            variable_df["category__name"] = (
                variable_df["category__name"]
                .fillna(variable_df["category_id"])
                .astype(str)
                .str.strip()
            )
            empty_names = variable_df["category__name"] == ""
            variable_df.loc[empty_names, "category__name"] = variable_df.loc[
                empty_names, "category_id"
            ]

        variable_df.attrs["validation_warnings"] = validation_warnings
        return variable_df

    def _annotate_group_stats(self, df: pd.DataFrame) -> pd.DataFrame:
        """Gán chỉ số baseline (`median`, `mad`, `q1`, `q3`, `upper_fence`, `comparison_group`) theo vector."""
        work = df.copy()
        if work.empty:
            return work

        # Vector hóa thống kê theo từng danh mục trước bằng groupby().transform().
        cat_grp = work.groupby("category_id")["amount"]
        cat_n = cat_grp.transform("count")
        cat_median = cat_grp.transform("median")
        cat_abs_dev = (work["amount"] - cat_median).abs()
        cat_mad = cat_abs_dev.groupby(work["category_id"]).transform("median")
        cat_q1 = work["category_id"].map(cat_grp.quantile(0.25))
        cat_q3 = work["category_id"].map(cat_grp.quantile(0.75))

        user_n = len(work)
        user_median = float(work["amount"].median())
        user_mad = float((work["amount"] - user_median).abs().median())
        user_q1 = float(work["amount"].quantile(0.25))
        user_q3 = float(work["amount"].quantile(0.75))

        use_cat = cat_n >= self._min_group_size
        use_user = (~use_cat) & (user_n >= self._min_user_fallback_size)

        work["_group_n"] = np.where(use_cat, cat_n, np.where(use_user, user_n, cat_n))
        work["_median"] = np.where(use_cat, cat_median, np.where(use_user, user_median, np.nan))
        work["_mad"] = np.where(use_cat, cat_mad, np.where(use_user, user_mad, np.nan))
        work["_q1"] = np.where(use_cat, cat_q1, np.where(use_user, user_q1, np.nan))
        work["_q3"] = np.where(use_cat, cat_q3, np.where(use_user, user_q3, np.nan))
        work["_iqr"] = work["_q3"] - work["_q1"]
        work["_upper_fence"] = work["_q3"] + self._iqr_k * work["_iqr"]
        work["_comparison_group"] = np.where(
            use_cat, "category", np.where(use_user, "user_all", "insufficient")
        )
        return work

    def has_enough_data(self, df: pd.DataFrame) -> bool:
        """Đủ dữ liệu khi có ít nhất 1 giao dịch thuộc nhóm danh mục >= 8 hoặc user >= 20."""
        if df.empty:
            return False
        cat_counts = df.groupby("category_id")["amount"].transform("count")
        if bool((cat_counts >= self._min_group_size).any()):
            return True
        return len(df) >= self._min_user_fallback_size

    def insufficient_result(self, df: pd.DataFrame) -> AnomalyResult:
        """Trả kết quả `INSUFFICIENT_DATA` minh bạch thay vì gắn cờ bừa khi mẫu quá nhỏ."""
        if not df.empty:
            local_dates = df["transaction_date"].dt.tz_convert(self.tz).dt.date
            window_start: date | None = min(local_dates)
            window_end: date | None = max(local_dates)
        else:
            window_start = None
            window_end = None

        meta = EngineMeta(
            engine=self.name,
            version=self.version,
            method="robust_z+iqr",
            params=self._params_dict(),
            reference_date=self.reference_date,
            window_start=window_start,
            window_end=window_end,
            n_input_rows=len(df),
            warnings=self.get_validation_warnings(df),
        )
        return AnomalyResult(
            status=AnalysisStatus.INSUFFICIENT_DATA,
            meta=meta,
            total_analyzed=len(df),
            anomaly_count=0,
            groups=(),
            anomalies=(),
        )

    def _build_reason(
        self,
        *,
        amount: float,
        median: float,
        upper_fence: float,
        robust_z: float | None,
        category_label: str,
        comparison_group: str,
    ) -> str:
        group_desc = (
            f"danh mục '{category_label}'"
            if comparison_group == "category"
            else "toàn bộ chi tiêu biến đổi của bạn"
        )
        if median > 0:
            ratio = amount / median
            ratio_text = f"gấp {ratio:.1f} lần trung vị {group_desc} ({_format_vnd(median)})"
        else:
            ratio_text = f"cao hơn trung vị {group_desc} ({_format_vnd(median)})"

        if robust_z is None:
            return (
                f"Khoản {_format_vnd(amount)} {ratio_text}, "
                f"vượt ngưỡng IQR {_format_vnd(upper_fence)} (áp dụng luật dự phòng khi MAD=0)."
            )
        return (
            f"Khoản {_format_vnd(amount)} {ratio_text}, "
            f"vượt ngưỡng IQR {_format_vnd(upper_fence)} (M={robust_z:.1f} >= {self._z_threshold})."
        )

    def compute(self, df: pd.DataFrame) -> AnomalyResult:
        """Tính phân phối từng nhóm so sánh và gắn cờ giao dịch bất thường theo vector."""
        warnings_list = list(self.get_validation_warnings(df))
        annotated = self._annotate_group_stats(df)

        valid_mask = annotated["_comparison_group"] != "insufficient"
        mad_vals = annotated["_mad"]
        amounts = annotated["amount"]
        medians = annotated["_median"]
        upper_fences = annotated["_upper_fence"]

        mad_positive = valid_mask & (mad_vals > 0.0)
        mad_zero = valid_mask & (mad_vals == 0.0)

        robust_z_arr = np.where(
            mad_positive,
            MODIFIED_Z_SCALE * (amounts - medians) / np.where(mad_positive, mad_vals, 1.0),
            np.nan,
        )

        min_amt_f = float(self._min_amount)
        flag_normal = (
            mad_positive
            & (robust_z_arr >= self._z_threshold)
            & (amounts > upper_fences)
            & (amounts >= min_amt_f)
        )
        # F9: Khi MAD = 0 (quá nửa nhóm trùng giá), dùng rào IQR AND >= 3 * median AND >= min_amount.
        flag_mad_zero = (
            mad_zero
            & (amounts > upper_fences)
            & (amounts >= self._median_multiple * medians)
            & (amounts >= min_amt_f)
        )
        if bool(mad_zero.any()) and "mad_zero_fallback" not in warnings_list:
            warnings_list.append("mad_zero_fallback")

        is_flagged = flag_normal | flag_mad_zero
        fallback_score = np.where(medians > 0.0, amounts / medians, 0.0)
        anomaly_scores = np.where(mad_positive, robust_z_arr, fallback_score)

        annotated["_robust_z"] = robust_z_arr
        annotated["_anomaly_score"] = np.round(np.nan_to_num(anomaly_scores, nan=0.0), 2)
        annotated["_is_flagged"] = is_flagged

        # Tổng hợp bảng thống kê nhóm bằng pandas groupby (mỗi nhóm 1 dòng) rồi đóng gói bất biến.
        cat_summary_df = annotated.loc[annotated["_comparison_group"] == "category"]
        groups_list: list[AnomalyGroupStats] = []
        if not cat_summary_df.empty:
            grouped = (
                cat_summary_df.groupby("category__name", as_index=False)
                .agg(
                    n=("_group_n", "first"),
                    median=("_median", "first"),
                    mad=("_mad", "first"),
                    q1=("_q1", "first"),
                    q3=("_q3", "first"),
                    upper_fence=("_upper_fence", "first"),
                )
                .sort_values("category__name")
            )
            for row in grouped.itertuples(index=False):
                groups_list.append(
                    AnomalyGroupStats(
                        category=str(row.category__name),
                        n=int(row.n),
                        median=_round_vnd(float(row.median)),
                        mad=_round_vnd(float(row.mad)),
                        q1=_round_vnd(float(row.q1)),
                        q3=_round_vnd(float(row.q3)),
                        upper_fence=_round_vnd(float(row.upper_fence)),
                        comparison_group="category",
                    )
                )

        user_all_df = annotated.loc[annotated["_comparison_group"] == "user_all"]
        if not user_all_df.empty:
            first_row = user_all_df.iloc[0]
            groups_list.append(
                AnomalyGroupStats(
                    category="user_all",
                    n=int(first_row["_group_n"]),
                    median=_round_vnd(float(first_row["_median"])),
                    mad=_round_vnd(float(first_row["_mad"])),
                    q1=_round_vnd(float(first_row["_q1"])),
                    q3=_round_vnd(float(first_row["_q3"])),
                    upper_fence=_round_vnd(float(first_row["_upper_fence"])),
                    comparison_group="user_all",
                )
            )

        flagged_df = annotated.loc[annotated["_is_flagged"]].copy()
        findings_list: list[AnomalyFinding] = []
        if not flagged_df.empty:
            flagged_df["_local_iso"] = (
                flagged_df["transaction_date"].dt.tz_convert(self.tz).map(lambda ts: ts.isoformat())
            )
            flagged_df = flagged_df.sort_values(["_local_iso", "id"])
            for row in flagged_df.to_dict("records"):
                z_raw = row["_robust_z"]
                z_val = None if np.isnan(z_raw) else round(float(z_raw), 2)
                reason = self._build_reason(
                    amount=float(row["amount"]),
                    median=float(row["_median"]),
                    upper_fence=float(row["_upper_fence"]),
                    robust_z=z_val,
                    category_label=str(row["category__name"]),
                    comparison_group=str(row["_comparison_group"]),
                )
                findings_list.append(
                    AnomalyFinding(
                        id=str(row["id"]),
                        amount=_round_vnd(float(row["amount"])),
                        category=str(row["category__name"]),
                        transaction_date=str(row["_local_iso"]),
                        robust_z=z_val,
                        anomaly_score=round(float(row["_anomaly_score"]), 2),
                        upper_fence=_round_vnd(float(row["_upper_fence"])),
                        comparison_group=str(row["_comparison_group"]),
                        reason=reason,
                    )
                )

        local_dates = annotated["transaction_date"].dt.tz_convert(self.tz).dt.date
        meta = EngineMeta(
            engine=self.name,
            version=self.version,
            method="robust_z+iqr",
            params=self._params_dict(),
            reference_date=self.reference_date,
            window_start=min(local_dates),
            window_end=max(local_dates),
            n_input_rows=len(annotated),
            warnings=tuple(warnings_list),
        )
        return AnomalyResult(
            status=AnalysisStatus.OK,
            meta=meta,
            total_analyzed=len(annotated),
            anomaly_count=len(findings_list),
            groups=tuple(groups_list),
            anomalies=tuple(findings_list),
        )

    def evaluate_candidate(
        self,
        history: Sequence[Mapping[str, Any]] | pd.DataFrame,
        candidate: Mapping[str, Any],
    ) -> AnomalyCandidateEvaluation:
        """Đánh giá real-time một giao dịch ứng viên đối chiếu với lịch sử KHÔNG chứa chính nó (Q5.14)."""
        cand_id = str(candidate.get("id", "")).strip()
        cand_is_fixed = bool(candidate.get("is_fixed", False))
        cand_cat_id = str(candidate.get("category_id") or "").strip() or "UNCATEGORIZED"
        cand_cat_name = (
            str(candidate.get("category__name") or "").strip() or cand_cat_id
        )

        try:
            cand_amount = float(candidate["amount"])
        except (KeyError, TypeError, ValueError) as exc:
            raise InvalidEngineInputError(
                [{"row": None, "field": "amount", "message": "candidate thiếu amount hợp lệ."}]
            ) from exc

        if cand_is_fixed or cand_cat_id in self._fixed_category_ids:
            return AnomalyCandidateEvaluation(
                is_anomaly=False,
                anomaly_score=0.0,
                robust_z=None,
                upper_fence=None,
                comparison_group=None,
                reason=None,
            )

        hist_df = validate_transactions(history, self.required_columns, tz=self.tz)
        warnings_list = list(self.get_validation_warnings(hist_df))
        hist_df = self.preprocess(hist_df)

        # Đảm bảo tuyệt đối lịch sử không chứa chính giao dịch đang xét (chống data leakage Q5.14).
        if cand_id and not hist_df.empty and "id" in hist_df.columns:
            hist_df = hist_df.loc[hist_df["id"].astype(str).str.strip() != cand_id].copy()

        if hist_df.empty:
            return AnomalyCandidateEvaluation(
                is_anomaly=False,
                anomaly_score=0.0,
                robust_z=None,
                upper_fence=None,
                comparison_group="insufficient",
                reason=None,
                warnings=tuple(warnings_list),
            )

        cat_df = hist_df.loc[hist_df["category_id"] == cand_cat_id, "amount"]
        if len(cat_df) >= self._min_group_size:
            baseline_series = cat_df
            comparison_group = "category"
        elif len(hist_df) >= self._min_user_fallback_size:
            baseline_series = hist_df["amount"]
            comparison_group = "user_all"
        else:
            return AnomalyCandidateEvaluation(
                is_anomaly=False,
                anomaly_score=0.0,
                robust_z=None,
                upper_fence=None,
                comparison_group="insufficient",
                reason=None,
                warnings=tuple(warnings_list),
            )

        median = float(baseline_series.median())
        mad = float((baseline_series - median).abs().median())
        q1 = float(baseline_series.quantile(0.25))
        q3 = float(baseline_series.quantile(0.75))
        upper_fence = q3 + self._iqr_k * (q3 - q1)
        min_amt_f = float(self._min_amount)

        if mad > 0.0:
            robust_z = MODIFIED_Z_SCALE * (cand_amount - median) / mad
            is_flagged = (
                (robust_z >= self._z_threshold)
                and (cand_amount > upper_fence)
                and (cand_amount >= min_amt_f)
            )
            score = round(float(robust_z), 2)
            z_out: float | None = round(float(robust_z), 2)
        else:
            if "mad_zero_fallback" not in warnings_list:
                warnings_list.append("mad_zero_fallback")
            is_flagged = (
                (cand_amount > upper_fence)
                and (cand_amount >= self._median_multiple * median)
                and (cand_amount >= min_amt_f)
            )
            score = round(cand_amount / median, 2) if median > 0.0 else 0.0
            z_out = None

        reason = (
            self._build_reason(
                amount=cand_amount,
                median=median,
                upper_fence=upper_fence,
                robust_z=z_out,
                category_label=cand_cat_name,
                comparison_group=comparison_group,
            )
            if is_flagged
            else None
        )
        return AnomalyCandidateEvaluation(
            is_anomaly=bool(is_flagged),
            anomaly_score=score,
            robust_z=z_out,
            upper_fence=_round_vnd(upper_fence),
            comparison_group=comparison_group,
            reason=reason,
            warnings=tuple(warnings_list),
        )


# Aliases cũ tạm giữ trong lúc chuyển toàn bộ caller sang tên chuẩn ở Pha 4 (D4).
AnomalyDetectionEngine = SpendingAnomalyDetector
AnomalyDetector = SpendingAnomalyDetector
