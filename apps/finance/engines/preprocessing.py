"""Tiền xử lý chuỗi thời gian chi tiêu thuần Python cho tầng Engine (`preprocessing.py`).

Chức năng chính:
- `to_local_daily_series()`: quy đổi mốc thời gian về múi giờ địa phương trước khi
  cắt về 00:00 (sửa lỗi F4/G4 chia ngày theo UTC), gom tổng theo ngày và `reindex`
  đủ tới ngày kết thúc cửa sổ (sửa lỗi G5/CS02 bỏ quên ngày 0đ).
- `split_fixed_variable()`: tách khoản chi cố định (tiền phòng KTX, gói 4G...) khỏi
  chi tiêu biến đổi hằng ngày (sửa lỗi G7/CS03).
"""
from __future__ import annotations

from collections.abc import Set as AbstractSet
from datetime import date, tzinfo

import pandas as pd

from apps.finance.engines.contracts import VN_TZ
from apps.finance.engines.exceptions import InvalidEngineInputError


def to_local_daily_series(
    df: pd.DataFrame,
    *,
    tz: tzinfo = VN_TZ,
    start: date,
    end: date,
    value_col: str = "amount",
) -> pd.Series:
    """Chuyển bảng giao dịch thành chuỗi tổng chi tiêu mỗi ngày theo đúng múi giờ `tz`.

    Vì sao:
        1. Code cũ chuyển sang UTC rồi cắt giờ (`G4`/`F4`) khiến giao dịch 06:30 sáng giờ VN
           (tức 23:30 UTC hôm trước) bị dồn sang ngày hôm qua. Phải `tz_convert` TRƯỚC `normalize()`.
        2. `resample('D')` chỉ chạy từ giao dịch đầu đến giao dịch cuối; những ngày gần nhất
           không phát sinh chi tiêu bị bỏ qua khiến burn rate tăng giả tạo (`G5`/`CS02`).

    Công thức:
        1. `local_ts = tz_convert(tz)` -> `normalize()` (đưa về 00:00:00 tại múi giờ `tz`).
        2. `resample('D').sum()` -> tổng chi từng ngày.
        3. `reindex(pd.date_range(start, end, freq='D', tz=tz), fill_value=0.0)`.

    Input:
        - `df`: DataFrame đã qua `validate_transactions` (hoặc có cột `transaction_date` và `value_col`).
        - `tz`: Múi giờ địa phương (mặc định `Asia/Ho_Chi_Minh`).
        - `start`, `end`: Ngày bắt đầu và kết thúc cửa sổ (`start <= end`, keyword-only).
        - `value_col`: Tên cột giá trị số tiền (mặc định `"amount"`).
    Output:
        `pd.Series` (`dtype=float64`) có `DatetimeIndex` liên tục đúng `(end - start).days + 1` ngày.
    Giới hạn: Các giao dịch nằm ngoài `[start, end]` sẽ không xuất hiện trong chuỗi đầu ra.
    Ví dụ:
        Chi 50.000đ cách ngày trong 30 ngày -> `Series` độ dài 30 với 15 ngày `50000.0` và 15 ngày `0.0`.
    """
    if start > end:
        raise InvalidEngineInputError(
            [
                {
                    "row": None,
                    "field": "start",
                    "message": f"Ngày bắt đầu ({start}) không được lớn hơn ngày kết thúc ({end}).",
                }
            ]
        )

    full_index = pd.date_range(start=start, end=end, freq="D", tz=tz)
    if df.empty:
        return pd.Series(0.0, index=full_index, dtype="float64", name=value_col)

    if "transaction_date" not in df.columns or value_col not in df.columns:
        raise InvalidEngineInputError(
            [
                {
                    "row": None,
                    "field": "columns",
                    "message": f"DataFrame thiếu cột 'transaction_date' hoặc '{value_col}'.",
                }
            ]
        )

    ts_series = pd.to_datetime(df["transaction_date"])
    if ts_series.dt.tz is None:
        local_ts = ts_series.dt.tz_localize(tz)
    else:
        local_ts = ts_series.dt.tz_convert(tz)

    normalized_day = local_ts.dt.normalize()
    daily_sum = (
        pd.DataFrame({"_day": normalized_day, value_col: df[value_col].astype("float64")})
        .set_index("_day")[value_col]
        .resample("D")
        .sum()
    )

    # Bắt buộc reindex kéo tới `end` (`reference_date`): nếu không, những ngày cuối không chi tiêu
    # sẽ biến mất khỏi chuỗi của `resample('D')`, làm burn rate ước lượng cao hơn thực tế (CS02).
    daily_series = daily_sum.reindex(full_index, fill_value=0.0).astype("float64")
    daily_series.name = value_col
    return daily_series


def split_fixed_variable(
    df: pd.DataFrame,
    fixed_category_ids: AbstractSet[str] = frozenset(),
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Tách DataFrame giao dịch thành 2 phần: chi cố định (`fixed_df`) và chi biến đổi (`variable_df`).

    Vì sao:
        Tiền phòng KTX 450.000đ đóng vào đầu tháng không phải tốc độ đốt tiền sinh hoạt hằng ngày.
        Nếu tính chung vào chuỗi chi biến đổi thì burn rate tuần đầu tháng bị thổi phồng (`G7`/`CS03`).
    Quy tắc:
        Một giao dịch thuộc nhóm cố định khi:
        - cột `is_fixed` có giá trị `True`, HOẶC
        - `category_id` (so sánh dạng chuỗi đã `.strip()`) nằm trong `fixed_category_ids`.
    Input:   `df` (`pd.DataFrame`) và `fixed_category_ids` (tập ID danh mục gắn `RecurringBill`).
    Output:  Tuple `(fixed_df, variable_df)` với bản sao độc lập và giữ nguyên `df.attrs`.
    Giới hạn: Phụ thuộc danh mục được gắn `RecurringBill` đang hoạt động (Q3.7).
    Ví dụ:   30 bữa cơm 50k + 1 hóa đơn phòng KTX 450k -> `fixed_df` có 1 dòng (450k),
             `variable_df` có 30 dòng (50k/ngày).
    """
    if df.empty:
        fixed_empty = df.iloc[0:0].copy()
        variable_empty = df.iloc[0:0].copy()
        fixed_empty.attrs = dict(df.attrs)
        variable_empty.attrs = dict(df.attrs)
        return fixed_empty, variable_empty

    normalized_ids = {
        str(cid).strip() for cid in fixed_category_ids if cid is not None and str(cid).strip()
    }

    is_fixed_mask = pd.Series(False, index=df.index, dtype=bool)
    if "is_fixed" in df.columns:
        is_fixed_mask = is_fixed_mask | df["is_fixed"].fillna(False).astype(bool)
    if normalized_ids and "category_id" in df.columns:
        cat_match = df["category_id"].astype(str).str.strip().isin(normalized_ids)
        is_fixed_mask = is_fixed_mask | cat_match

    fixed_df = df.loc[is_fixed_mask].copy()
    variable_df = df.loc[~is_fixed_mask].copy()
    fixed_df.attrs = dict(df.attrs)
    variable_df.attrs = dict(df.attrs)
    return fixed_df, variable_df
