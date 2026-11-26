"""Kiểm tra và chuẩn hóa dữ liệu giao dịch đầu vào ở biên Engine (`validate_transactions`).

Mọi dữ liệu đi vào `BaseFinancialAnalyzer.analyze()` đều đi qua hàm này trước tiên để:
- Phân biệt rành mạch tập rỗng hợp lệ (người dùng mới) với dữ liệu sai kiểu/hỏng.
- Đổi toàn bộ mốc thời gian về múi giờ địa phương (`tz`, mặc định Việt Nam) trước khi chia ngày.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence, Set as AbstractSet
from datetime import date, datetime, tzinfo
from typing import Any, Final

import pandas as pd

from apps.finance.engines.contracts import VN_TZ
from apps.finance.engines.exceptions import InvalidEngineInputError

DEFAULT_REQUIRED_COLUMNS: Final[frozenset[str]] = frozenset(
    {"id", "amount", "transaction_date"}
)
_CORE_COLUMN_ORDER: Final[tuple[str, ...]] = ("id", "amount", "transaction_date")


def _is_missing_scalar(value: Any) -> bool:
    """Kiểm tra giá trị đơn có bị thiếu (`None`, `NaN`, `pd.NA`, `pd.NaT`) hay không."""
    if value is None:
        return True
    try:
        result = pd.isna(value)
    except (TypeError, ValueError):
        return False
    # pd.isna trên list/array trả về ndarray; chỉ coi là thiếu khi kết quả là scalar bool.
    return bool(result) if isinstance(result, (bool,)) or getattr(result, "ndim", 0) == 0 else False


def _ordered_columns(required_columns: AbstractSet[str]) -> list[str]:
    """Sắp xếp cột cốt lõi trước rồi mới tới các cột phụ theo thứ tự chữ cái cho ổn định."""
    ordered = [col for col in _CORE_COLUMN_ORDER if col in required_columns]
    extras = sorted(col for col in required_columns if col not in _CORE_COLUMN_ORDER)
    return ordered + extras


def _empty_validated_dataframe(
    required_columns: AbstractSet[str],
    tz: tzinfo,
) -> pd.DataFrame:
    """Tạo DataFrame rỗng đúng schema và kiểu cột chuẩn cho trường hợp chưa có giao dịch."""
    columns = _ordered_columns(required_columns)
    data: dict[str, pd.Series] = {}
    for col in columns:
        if col == "amount":
            data[col] = pd.Series(dtype="float64")
        elif col == "transaction_date":
            data[col] = pd.Series(dtype=pd.DatetimeTZDtype("ns", tz=tz))
        else:
            data[col] = pd.Series(dtype="object")
    df = pd.DataFrame(data)
    df.attrs["validation_warnings"] = ()
    return df


def _add_warning(warnings: list[str], code: str) -> None:
    """Ghi mã cảnh báo tối đa 1 lần nhưng vẫn giữ nguyên thứ tự xuất hiện."""
    if code not in warnings:
        warnings.append(code)


def validate_transactions(
    records: Sequence[Mapping[str, Any]] | pd.DataFrame,
    required_columns: AbstractSet[str] = DEFAULT_REQUIRED_COLUMNS,
    *,
    tz: tzinfo = VN_TZ,
) -> pd.DataFrame:
    """Kiểm tra hợp lệ và chuẩn hóa danh sách/DataFrame giao dịch trước khi đưa vào Engine.

    Vì sao:
        - Engine cũ không kiểm tra đầu vào khiến `amount="abc"`, ngày sai hoặc múi giờ UTC
          gây lỗi âm thầm hoặc chia ngày sai giờ Việt Nam.
        - Gom đủ mọi lỗi trên toàn bộ dòng trước khi ném `InvalidEngineInputError` giúp caller
          thấy hết các dòng hỏng trong một lần gọi thay vì sửa từng dòng một.
    Quy tắc:
        - Input rỗng (`[]` hoặc `DataFrame` 0 dòng): hợp lệ (người dùng mới) -> trả DataFrame rỗng
          đúng cột bắt buộc, không ném lỗi.
        - `id`: bắt buộc không rỗng và không trùng lặp giữa các dòng.
        - `amount`: không phải `bool`, ép được sang `float` hữu hạn (không `NaN`/`Inf`), và `> 0`.
        - `transaction_date`: parse được thành mốc thời gian; nếu datetime naive (không có múi giờ)
          thì gán múi giờ `tz` và ghi warning `"naive_datetime_assumed_local"`; nếu đã có múi giờ
          thì quy đổi sang `tz`.
        - Cột tùy chọn (nếu có): `category_id` / `category__name` thiếu -> `"UNCATEGORIZED"`;
          `category__is_essential` thiếu -> `True` kèm warning `"missing_is_essential_assumed_true"`.
    Input:   `records` (`Sequence[Mapping]` hoặc `pd.DataFrame`), `required_columns`, `tz` (keyword-only).
    Output:  `pd.DataFrame` sạch có `df.attrs["validation_warnings"]` là `tuple[str, ...]`.
    Giới hạn: Kiểm tra tính nhất quán theo từng batch; không truy vấn CSDL để đối chiếu FK.
    Ví dụ:
        `[{"id": "1", "amount": Decimal("40000"), "transaction_date": "2026-11-04T23:30:00Z"}]`
        -> DataFrame 1 dòng với `amount = 40000.0` và `transaction_date = 2026-11-05 06:30:00+07:00`.
    """
    if isinstance(records, pd.DataFrame):
        if records.empty:
            return _empty_validated_dataframe(required_columns, tz)
        raw_rows: list[Any] = records.to_dict(orient="records")
    elif isinstance(records, Sequence) and not isinstance(records, (str, bytes, bytearray)):
        if len(records) == 0:
            return _empty_validated_dataframe(required_columns, tz)
        raw_rows = list(records)
    else:
        raise InvalidEngineInputError(
            [
                {
                    "row": None,
                    "field": "records",
                    "message": "records phải là Sequence[Mapping] hoặc pandas.DataFrame.",
                }
            ]
        )

    errors: list[dict[str, Any]] = []
    warnings: list[str] = []
    seen_ids: dict[str, int] = {}
    cleaned_rows: list[dict[str, Any]] = []

    for row_idx, raw_row in enumerate(raw_rows):
        if not isinstance(raw_row, Mapping):
            errors.append(
                {
                    "row": row_idx,
                    "field": "row",
                    "message": "Mỗi dòng giao dịch phải là Mapping (ví dụ dict).",
                }
            )
            continue

        row_dict = dict(raw_row)
        row_has_error = False

        # Kiểm tra trước sự hiện diện của mọi cột bắt buộc được khai báo bởi engine cụ thể.
        missing_required: set[str] = set()
        for col in sorted(required_columns):
            if col not in row_dict or _is_missing_scalar(row_dict[col]):
                missing_required.add(col)
                errors.append(
                    {
                        "row": row_idx,
                        "field": col,
                        "message": f"Thiếu trường bắt buộc '{col}'.",
                    }
                )
                row_has_error = True

        # Kiểm tra id nếu là cột bắt buộc hoặc có mặt trong dữ liệu.
        if "id" not in missing_required and ("id" in required_columns or "id" in row_dict):
            raw_id = row_dict.get("id")
            if isinstance(raw_id, bool) or _is_missing_scalar(raw_id):
                errors.append(
                    {
                        "row": row_idx,
                        "field": "id",
                        "message": "id phải là chuỗi/mã định danh hợp lệ, không được rỗng.",
                    }
                )
                row_has_error = True
            else:
                normalized_id = str(raw_id).strip()
                if not normalized_id:
                    errors.append(
                        {
                            "row": row_idx,
                            "field": "id",
                            "message": "id không được là chuỗi rỗng.",
                        }
                    )
                    row_has_error = True
                elif normalized_id in seen_ids:
                    errors.append(
                        {
                            "row": row_idx,
                            "field": "id",
                            "message": (
                                f"id '{normalized_id}' bị trùng "
                                f"(đã xuất hiện ở dòng {seen_ids[normalized_id]})."
                            ),
                        }
                    )
                    row_has_error = True
                else:
                    seen_ids[normalized_id] = row_idx
                    row_dict["id"] = normalized_id

        # Kiểm tra amount: chặn bool (vì bool kế thừa int trong Python), NaN/Inf, chữ và <= 0.
        if "amount" not in missing_required and (
            "amount" in required_columns or "amount" in row_dict
        ):
            raw_amount = row_dict.get("amount")
            if isinstance(raw_amount, bool) or _is_missing_scalar(raw_amount):
                errors.append(
                    {
                        "row": row_idx,
                        "field": "amount",
                        "message": "amount phải là số thực/Decimal hợp lệ lớn hơn 0.",
                    }
                )
                row_has_error = True
            else:
                try:
                    numeric_amount = float(raw_amount)
                except (TypeError, ValueError):
                    errors.append(
                        {
                            "row": row_idx,
                            "field": "amount",
                            "message": f"amount '{raw_amount}' không ép được sang số.",
                        }
                    )
                    row_has_error = True
                else:
                    if not math.isfinite(numeric_amount):
                        errors.append(
                            {
                                "row": row_idx,
                                "field": "amount",
                                "message": "amount phải là số hữu hạn (không phải NaN/Inf).",
                            }
                        )
                        row_has_error = True
                    elif numeric_amount <= 0:
                        errors.append(
                            {
                                "row": row_idx,
                                "field": "amount",
                                "message": f"amount ({numeric_amount}) phải lớn hơn 0.",
                            }
                        )
                        row_has_error = True
                    else:
                        row_dict["amount"] = numeric_amount

        # Kiểm tra transaction_date và chuẩn hóa về múi giờ tz.
        if "transaction_date" not in missing_required and (
            "transaction_date" in required_columns or "transaction_date" in row_dict
        ):
            raw_dt = row_dict.get("transaction_date")
            # Chặn số nguyên/số thực rời rạc vì pd.Timestamp(12345) tự hiểu là epoch nanoseconds.
            if (
                isinstance(raw_dt, (bool, int, float))
                or _is_missing_scalar(raw_dt)
                or (isinstance(raw_dt, str) and not raw_dt.strip())
            ):
                errors.append(
                    {
                        "row": row_idx,
                        "field": "transaction_date",
                        "message": f"transaction_date '{raw_dt}' không hợp lệ.",
                    }
                )
                row_has_error = True
            else:
                try:
                    if isinstance(raw_dt, date) and not isinstance(raw_dt, datetime):
                        parsed_ts = pd.Timestamp(
                            datetime(raw_dt.year, raw_dt.month, raw_dt.day)
                        )
                    else:
                        parsed_ts = pd.Timestamp(raw_dt)
                except (ValueError, TypeError, OverflowError):
                    parsed_ts = pd.NaT

                if pd.isna(parsed_ts):
                    errors.append(
                        {
                            "row": row_idx,
                            "field": "transaction_date",
                            "message": f"Không parse được transaction_date '{raw_dt}'.",
                        }
                    )
                    row_has_error = True
                else:
                    if parsed_ts.tzinfo is None:
                        parsed_ts = parsed_ts.tz_localize(tz)
                        _add_warning(warnings, "naive_datetime_assumed_local")
                    else:
                        parsed_ts = parsed_ts.tz_convert(tz)
                    row_dict["transaction_date"] = parsed_ts

        if not row_has_error:
            cleaned_rows.append(row_dict)

    if errors:
        raise InvalidEngineInputError(errors)

    df = pd.DataFrame(cleaned_rows)

    if "amount" in df.columns:
        df["amount"] = df["amount"].astype("float64")
    if "transaction_date" in df.columns:
        df["transaction_date"] = pd.to_datetime(df["transaction_date"], utc=False).dt.tz_convert(
            tz
        )

    for cat_col in ("category_id", "category__name"):
        if cat_col in df.columns:
            df[cat_col] = df[cat_col].apply(
                lambda val: "UNCATEGORIZED"
                if _is_missing_scalar(val) or not str(val).strip()
                else str(val).strip()
            )

    if "category__is_essential" in df.columns:
        has_missing_essential = any(_is_missing_scalar(v) for v in df["category__is_essential"])
        if has_missing_essential:
            # Giả định thận trọng (mặc định là thiết yếu) để tránh đánh giá sai cơ cấu chi.
            _add_warning(warnings, "missing_is_essential_assumed_true")
        df["category__is_essential"] = df["category__is_essential"].apply(
            lambda val: True if _is_missing_scalar(val) else bool(val)
        )

    df.attrs["validation_warnings"] = tuple(warnings)
    return df
