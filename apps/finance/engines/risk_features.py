"""Trích xuất 9 đặc trưng rủi ro tài chính dùng CHUNG cho huấn luyện (Berka) và serving (app).

Vì sao dùng chung một hàm cho cả 2 phía:
    Nếu script huấn luyện tự tính đặc trưng theo một cách và API tính theo cách khác, mô hình sẽ
    nhận dữ liệu "lệch" so với lúc học (train/serve skew) và dự đoán sai mà không báo lỗi.
    `scripts/research/train_risk_berka.py` và `MLRiskClassifier` đều gọi `compute_risk_features()`.

Vì sao mọi đặc trưng đều là TỶ LỆ:
    Mô hình học trên dữ liệu ngân hàng Séc (đơn vị CZK, thập niên 1990) rồi áp cho sinh viên
    Việt Nam (VNĐ). Chia cho "thu nhập trung bình mỗi tháng" làm các đặc trưng không phụ thuộc
    đơn vị tiền tệ (ví dụ `min_balance_months = 0,5` nghĩa là số dư thấp nhất bằng nửa tháng thu nhập
    ở cả hai nơi). Đặc trưng phụ thuộc tần suất giao dịch (ví dụ độ biến động chi theo NGÀY) bị
    thay bằng phiên bản theo TUẦN vì khách hàng Berka vài ngày mới có 1 giao dịch còn sinh viên
    chi mỗi ngày.

Quy ước dữ liệu đầu vào (DataFrame đã qua `validate_transactions`):
    - `transaction_date`: mốc thời gian có múi giờ; `amount > 0`.
    - `transaction_type`: `"INCOME"` (tiền vào) hoặc `"EXPENSE"` (tiền ra); loại khác bị bỏ qua
      (chuyển khoản nội bộ giữa 2 ví của cùng người không làm đổi tổng số dư).
    - `category_id` / `is_fixed` (tùy chọn): xác định khoản chi cố định (tiền phòng KTX, 4G...).
"""
from __future__ import annotations

from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import date, timedelta, tzinfo
from types import MappingProxyType
from typing import Final, Mapping

import numpy as np
import pandas as pd

from apps.finance.engines.contracts import VN_TZ
from apps.finance.engines.exceptions import InvalidEngineInputError

DEFAULT_RISK_WINDOW_DAYS: Final[int] = 60
INCOME_TYPE: Final[str] = "INCOME"
EXPENSE_TYPE: Final[str] = "EXPENSE"

# Thứ tự cột cố định: mô hình được huấn luyện đúng theo thứ tự này.
RISK_FEATURE_NAMES: Final[tuple[str, ...]] = (
    "expense_to_income",
    "min_balance_months",
    "end_balance_months",
    "mean_balance_months",
    "low_balance_day_share",
    "weekly_expense_cv",
    "fixed_expense_share",
    "balance_trend_months",
    "expense_growth",
)

RISK_FEATURE_DESCRIPTIONS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "expense_to_income": "Tổng chi / tổng thu trong cửa sổ (> 1 nghĩa là tiêu nhiều hơn kiếm).",
        "min_balance_months": "Số dư thấp nhất trong cửa sổ, tính bằng số tháng thu nhập.",
        "end_balance_months": "Số dư tại ngày tham chiếu, tính bằng số tháng thu nhập.",
        "mean_balance_months": "Số dư trung bình cuối ngày, tính bằng số tháng thu nhập.",
        "low_balance_day_share": "Tỷ lệ ngày có số dư dưới nửa tháng thu nhập.",
        "weekly_expense_cv": "Độ biến động chi tiêu theo tuần (độ lệch chuẩn / trung bình).",
        "fixed_expense_share": "Tỷ trọng khoản chi cố định (hóa đơn định kỳ) trong tổng chi.",
        "balance_trend_months": "Số dư cuối cửa sổ trừ đầu cửa sổ, tính bằng số tháng thu nhập.",
        "expense_growth": "Tổng chi nửa sau cửa sổ / tổng chi nửa đầu (> 1 nghĩa là chi đang tăng).",
    }
)

# Kẹp giá trị cực đoan để 1 tài khoản bất thường không kéo lệch mô hình cây quyết định.
_BALANCE_CLIP: Final[tuple[float, float]] = (-3.0, 24.0)
_TREND_CLIP: Final[tuple[float, float]] = (-6.0, 6.0)
_RATIO_CLIP_MAX: Final[float] = 5.0
_LOW_BALANCE_FRACTION: Final[float] = 0.5
_DAYS_PER_MONTH: Final[float] = 30.0


@dataclass(frozen=True, slots=True)
class RiskFeatureVector:
    """Kết quả trích xuất đặc trưng kèm số liệu chẩn đoán để giải thích và kiểm thử.

    - `values`: 9 đặc trưng theo đúng thứ tự `RISK_FEATURE_NAMES`.
    - `history_days`: số ngày từ giao dịch đầu tiên đến `reference_date` (không cắt theo cửa sổ).
    - `balance_at_reference`: số dư dựng lại tại cuối ngày `reference_date`.
    """

    values: Mapping[str, float]
    window_start: date
    window_end: date
    history_days: int
    income_total: float
    expense_total: float
    balance_at_reference: float

    def __post_init__(self) -> None:
        if not isinstance(self.values, MappingProxyType):
            object.__setattr__(self, "values", MappingProxyType(dict(self.values)))


def _fixed_mask(df: pd.DataFrame, fixed_category_ids: AbstractSet[str]) -> pd.Series:
    """Đánh dấu khoản cố định: cột `is_fixed = True` hoặc `category_id` thuộc tập cố định."""
    mask = pd.Series(False, index=df.index)
    if "is_fixed" in df.columns:
        mask |= df["is_fixed"].fillna(False).astype(bool)
    if fixed_category_ids and "category_id" in df.columns:
        normalized = {str(cid).strip() for cid in fixed_category_ids}
        mask |= df["category_id"].astype(str).str.strip().isin(normalized)
    return mask


def compute_risk_features(
    df: pd.DataFrame,
    *,
    current_balance: float,
    reference_date: date,
    tz: tzinfo = VN_TZ,
    window_days: int = DEFAULT_RISK_WINDOW_DAYS,
    fixed_category_ids: AbstractSet[str] = frozenset(),
) -> RiskFeatureVector:
    """Tính 9 đặc trưng tỷ lệ trên cửa sổ `window_days` ngày kết thúc tại `reference_date`.

    Công thức (W = `window_days`, cửa sổ [ref − W + 1, ref], thu nhập tháng `I = max(thu / (W/30), 1)`):
        1. Dựng số dư: `số dư tại ref = current_balance − Σ dòng tiền SAU ref` (vì `current_balance`
           là số dư hiện tại, có thể muộn hơn `ref`). Số dư cuối mỗi ngày d trong cửa sổ:
           `eod(d) = số dư tại ref − Σ dòng tiền ròng của các ngày sau d (tới ref)`.
        2. `expense_to_income = min(chi / max(thu, 1), 5)`.
        3. `min/end/mean_balance_months = min/cuối/trung bình(eod) / I` (kẹp [-3, 24]).
        4. `low_balance_day_share = tỷ lệ ngày eod < 0,5 · I`.
        5. `weekly_expense_cv = std(tổng chi từng khối 7 ngày) / mean` (0 nếu không chi).
        6. `fixed_expense_share = chi cố định / tổng chi` (0 nếu không chi).
        7. `balance_trend_months = (eod cuối − eod đầu) / I` (kẹp [-6, 6]).
        8. `expense_growth = chi nửa sau / max(chi nửa đầu, 1)` (kẹp [0, 5]).
    Input:   DataFrame đã qua `validate_transactions`, có thêm cột `transaction_type`.
    Output:  `RiskFeatureVector` (bất biến).
    """
    if isinstance(window_days, bool) or not isinstance(window_days, int) or window_days < 14:
        raise InvalidEngineInputError(
            [{"row": None, "field": "window_days", "message": "window_days phải là số nguyên >= 14."}]
        )

    window_start = reference_date - timedelta(days=window_days - 1)
    days = pd.date_range(window_start, reference_date, freq="D")

    if df.empty:
        work = pd.DataFrame(
            {"local_day": pd.Series(dtype="datetime64[ns]"), "signed": pd.Series(dtype="float64"),
             "is_expense": pd.Series(dtype=bool), "is_fixed_row": pd.Series(dtype=bool)}
        )
    else:
        tx_type = df["transaction_type"].astype(str).str.strip().str.upper()
        keep = tx_type.isin((INCOME_TYPE, EXPENSE_TYPE))
        base = df.loc[keep]
        is_expense = tx_type.loc[keep].eq(EXPENSE_TYPE)
        # tz_convert TRƯỚC normalize để giao dịch 06:30 sáng giờ VN không bị dồn sang hôm trước.
        local_day = base["transaction_date"].dt.tz_convert(tz).dt.normalize().dt.tz_localize(None)
        amount = base["amount"].astype(float)
        work = pd.DataFrame(
            {
                "local_day": local_day,
                "signed": np.where(is_expense, -amount, amount),
                "is_expense": is_expense,
                "is_fixed_row": _fixed_mask(base, fixed_category_ids) & is_expense,
            }
        )

    ref_ts = pd.Timestamp(reference_date)
    start_ts = pd.Timestamp(window_start)
    history_days = 0
    if not work.empty:
        earliest = work["local_day"].min()
        if earliest <= ref_ts:
            history_days = int((ref_ts - earliest).days) + 1

    after_ref_net = float(work.loc[work["local_day"] > ref_ts, "signed"].sum())
    balance_at_ref = float(current_balance) - after_ref_net

    in_window = work[(work["local_day"] >= start_ts) & (work["local_day"] <= ref_ts)]
    daily_net = in_window.groupby("local_day")["signed"].sum().reindex(days, fill_value=0.0)
    # Tổng dòng tiền ròng của các ngày SAU mỗi ngày d (tới ref): cộng dồn ngược rồi lùi 1 ngày.
    net_after_day = daily_net[::-1].cumsum()[::-1].shift(-1, fill_value=0.0)
    eod_balance = balance_at_ref - net_after_day

    income_total = float(in_window.loc[~in_window["is_expense"], "signed"].sum())
    expense_rows = in_window[in_window["is_expense"]]
    expense_total = float(-expense_rows["signed"].sum())
    fixed_total = float(-expense_rows.loc[expense_rows["is_fixed_row"], "signed"].sum())

    monthly_income = max(income_total / (window_days / _DAYS_PER_MONTH), 1.0)
    daily_expense = (
        (-expense_rows.groupby("local_day")["signed"].sum()).reindex(days, fill_value=0.0)
    )
    weekly_expense = daily_expense.groupby(np.arange(len(daily_expense)) // 7).sum()
    weekly_mean = float(weekly_expense.mean())
    half = window_days // 2

    values = {
        "expense_to_income": min(expense_total / max(income_total, 1.0), _RATIO_CLIP_MAX),
        "min_balance_months": float(np.clip(eod_balance.min() / monthly_income, *_BALANCE_CLIP)),
        "end_balance_months": float(np.clip(balance_at_ref / monthly_income, *_BALANCE_CLIP)),
        "mean_balance_months": float(np.clip(eod_balance.mean() / monthly_income, *_BALANCE_CLIP)),
        "low_balance_day_share": float(
            (eod_balance < _LOW_BALANCE_FRACTION * monthly_income).mean()
        ),
        "weekly_expense_cv": (
            float(weekly_expense.std() / weekly_mean) if weekly_mean > 0 else 0.0
        ),
        "fixed_expense_share": fixed_total / expense_total if expense_total > 0 else 0.0,
        "balance_trend_months": float(
            np.clip((eod_balance.iloc[-1] - eod_balance.iloc[0]) / monthly_income, *_TREND_CLIP)
        ),
        "expense_growth": float(
            np.clip(
                daily_expense.iloc[half:].sum() / max(daily_expense.iloc[:half].sum(), 1.0),
                0.0,
                _RATIO_CLIP_MAX,
            )
        ),
    }
    return RiskFeatureVector(
        values={name: float(values[name]) for name in RISK_FEATURE_NAMES},
        window_start=window_start,
        window_end=reference_date,
        history_days=history_days,
        income_total=income_total,
        expense_total=expense_total,
        balance_at_reference=balance_at_ref,
    )
