"""Backtest tái lập so sánh 4 phương pháp ước lượng Burn-Rate trên dataset UIT 2452xxxx.

Cách chạy (Windows PowerShell, in tiếng Việt UTF-8):
    .\\.venv\\Scripts\\python.exe -X utf8 scripts/evaluate_burn_rate.py --seed 221

Quy trình đánh giá (theo kế hoạch W4.02):
    - Với mỗi sinh viên (24520001..24520006), dựng chuỗi chi tiêu biến đổi 30 ngày
      kết thúc tại `reference_date` (đã tách danh mục cố định gắn `RecurringBill` và
      lấp đầy ngày không chi = 0đ theo giờ Việt Nam).
    - Dùng 23 ngày đầu đưa vào `BurnRateForecaster` để lấy 4 dự báo
      (`mean_baseline`, `ewm_baseline`, `huber_daily_trend`, `linear_daily_trend`).
    - Kiểm tra trên 7 ngày cuối: tính MAE (VNĐ/ngày) trên toàn bộ 7 ngày và
      MAPE (%) trên các ngày có chi tiêu > 0 (vì MAPE bùng nổ khi mẫu số = 0).
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from apps.finance.engines.contracts import VN_TZ
from apps.finance.engines.burn_rate_engine import BurnRateForecaster
from apps.finance.engines.preprocessing import split_fixed_variable, to_local_daily_series
from apps.finance.engines.validation import validate_transactions

DEFAULT_CSV_PATH = ROOT_DIR / "data" / "uit_student_expenses_dataset.csv"
DEFAULT_REFERENCE_DATE = date(2026, 11, 23)
METHODS = ("mean_baseline", "ewm_baseline", "huber_daily_trend", "linear_daily_trend")

# Danh mục có RecurringBill đang hoạt động tương ứng cấu hình seed_data.py
FIXED_CATEGORIES_BY_STUDENT: dict[str, frozenset[str]] = {
    "24520001": frozenset(
        {"Tiền phòng KTX & Điện nước", "Viễn thông & Internet 4G", "Di chuyển & Xe buýt"}
    ),
    "24520002": frozenset({"Tiền phòng KTX & Điện nước", "Viễn thông & Internet 4G"}),
    "24520003": frozenset({"Tiền phòng KTX & Điện nước", "Viễn thông & Internet 4G"}),
    "24520004": frozenset({"Tiền phòng KTX & Điện nước", "Viễn thông & Internet 4G"}),
    "24520005": frozenset({"Tiền phòng KTX & Điện nước", "Viễn thông & Internet 4G"}),
    "24520006": frozenset({"Tiền phòng KTX & Điện nước", "Viễn thông & Internet 4G"}),
}


def _current_month_ts(
    now_dt: datetime, preferred_day_offset: int, hour: int, minute: int
) -> datetime:
    """Ánh xạ timestamp `force_current_month=1` giống logic của `seed_data.py`."""
    safe_days_back = min(max(preferred_day_offset, 0), max(now_dt.day - 1, 0))
    candidate = (now_dt - timedelta(days=safe_days_back)).replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )
    if candidate > now_dt:
        earlier = now_dt - timedelta(
            minutes=min(now_dt.hour * 60 + now_dt.minute, (minute % 45) + 5)
        )
        if earlier.month == now_dt.month and earlier.year == now_dt.year:
            return earlier.replace(second=0, microsecond=0)
        return now_dt.replace(second=0, microsecond=0)
    return candidate


def load_student_records(
    csv_path: Path, reference_date: date, seed: int
) -> dict[str, list[dict[str, Any]]]:
    """Đọc CSV và quy đổi giao dịch `EXPENSE` thành list dict chuẩn contract cho từng SV."""
    # Giữ RNG theo --seed để bất kỳ bước chọn/xáo trộn kiểm chứng nào đều tái lập 100%.
    _ = random.Random(seed)
    now_dt = datetime(
        reference_date.year, reference_date.month, reference_date.day, 12, 0, tzinfo=VN_TZ
    )
    by_student: dict[str, list[dict[str, Any]]] = {}

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row_idx, row in enumerate(reader):
            if row["transaction_type"] != "EXPENSE":
                continue
            student_code = str(row["student_code"]).strip()
            day_offset = int(row["day_offset"])
            hour = int(row["hour"])
            minute = int(row["minute"])

            if row["force_current_month"] == "1":
                tx_dt = _current_month_ts(now_dt, day_offset, hour, minute)
            else:
                tx_dt = (now_dt - timedelta(days=day_offset)).replace(
                    hour=hour, minute=minute, second=0, microsecond=0
                )

            cat_name = (row["category_name"] or "").strip() or "UNCATEGORIZED"
            by_student.setdefault(student_code, []).append(
                {
                    "id": f"{student_code}-{row_idx}",
                    "amount": Decimal(str(row["amount_vnd"])),
                    "transaction_date": tx_dt,
                    "category_id": cat_name,
                    "category__name": cat_name,
                    "category__is_essential": row["is_essential"] == "1",
                    "note": row["note"],
                }
            )
    return dict(sorted(by_student.items()))


def evaluate_backtest(
    csv_path: Path,
    reference_date: date,
    seed: int,
    train_days: int = 23,
    test_days: int = 7,
) -> list[dict[str, Any]]:
    """Chạy backtest walk-forward 23/7 cho toàn bộ 6 sinh viên trong dataset."""
    lookback_days = train_days + test_days
    window_start = reference_date - timedelta(days=lookback_days - 1)
    train_end = window_start + timedelta(days=train_days - 1)
    test_start = train_end + timedelta(days=1)

    records_by_student = load_student_records(csv_path, reference_date, seed)
    results: list[dict[str, Any]] = []

    for student_code, records in records_by_student.items():
        fixed_cats = FIXED_CATEGORIES_BY_STUDENT.get(
            student_code, frozenset({"Tiền phòng KTX & Điện nước"})
        )
        forecaster = BurnRateForecaster(
            reference_date=train_end,
            tz=VN_TZ,
            current_balance=Decimal("3000000"),
            fixed_category_ids=fixed_cats,
            lookback_days=train_days,
        )
        train_result = forecaster.analyze(records)

        # Dựng chuỗi 7 ngày kiểm tra [test_start, reference_date] cho đúng chi biến đổi.
        validated_df = validate_transactions(records, tz=VN_TZ)
        _, variable_df = split_fixed_variable(validated_df, fixed_cats)
        test_series = to_local_daily_series(
            variable_df, tz=VN_TZ, start=test_start, end=reference_date
        )
        y_test = test_series.to_numpy(dtype=float)
        nonzero_mask = y_test > 0.0

        mae_by_method: dict[str, int] = {}
        mape_by_method: dict[str, float] = {}
        for method in METHODS:
            pred = float(train_result.method_comparison[method])
            mae_by_method[method] = round(float(np.mean(np.abs(y_test - pred))))
            if np.any(nonzero_mask):
                mape_by_method[method] = round(
                    float(
                        np.mean(np.abs(y_test[nonzero_mask] - pred) / y_test[nonzero_mask])
                        * 100.0
                    ),
                    1,
                )
            else:
                mape_by_method[method] = 0.0

        best_method = min(METHODS, key=lambda m: mae_by_method[m])
        results.append(
            {
                "student_code": student_code,
                "train_days": train_days,
                "test_days": test_days,
                "zero_days_in_test": int(np.sum(~nonzero_mask)),
                "preds": {m: int(train_result.method_comparison[m]) for m in METHODS},
                "mae": mae_by_method,
                "mape": mape_by_method,
                "best_method": best_method,
            }
        )

    return results


def format_markdown_report(
    rows: list[dict[str, Any]], *, reference_date: date, seed: int
) -> str:
    """Định dạng kết quả backtest thành bảng Markdown kèm kết luận thực nghiệm."""
    lines = [
        f"Backtest Burn-Rate (seed={seed}, reference_date={reference_date.isoformat()}, train=23 ngày, test=7 ngày)",
        "",
        "| SV | Mean MAE (đ) | EWM MAE (đ) | Huber MAE (đ) | Linear MAE (đ) | Huber MAPE* (%) | Tốt nhất (MAE) |",
        "| :-- | --: | --: | --: | --: | --: | :-- |",
    ]
    win_counts: dict[str, int] = {m: 0 for m in METHODS}
    for row in rows:
        mae = row["mae"]
        win_counts[row["best_method"]] += 1
        lines.append(
            f"| {row['student_code']} "
            f"| {mae['mean_baseline']:,} "
            f"| {mae['ewm_baseline']:,} "
            f"| {mae['huber_daily_trend']:,} "
            f"| {mae['linear_daily_trend']:,} "
            f"| {row['mape']['huber_daily_trend']:.1f}% "
            f"| `{row['best_method']}` |"
        )

    avg_mae = {
        m: round(float(np.mean([row["mae"][m] for row in rows]))) for m in METHODS
    }
    avg_mape = {
        m: round(float(np.mean([row["mape"][m] for row in rows])), 1) for m in METHODS
    }
    overall_best = min(METHODS, key=lambda m: avg_mae[m])

    lines.append(
        f"| **Trung bình (6 SV)** "
        f"| **{avg_mae['mean_baseline']:,}** "
        f"| **{avg_mae['ewm_baseline']:,}** "
        f"| **{avg_mae['huber_daily_trend']:,}** "
        f"| **{avg_mae['linear_daily_trend']:,}** "
        f"| **{avg_mape['huber_daily_trend']:.1f}%** "
        f"| **`{overall_best}`** |"
    )
    lines.extend(
        [
            "",
            "*Ghi chú: MAPE chỉ tính trên các ngày test có chi tiêu > 0đ để tránh chia cho 0; MAE tính trên toàn bộ 7 ngày.*",
            f"Số SV đạt MAE thấp nhất theo phương pháp: {win_counts}",
            f"Mean MAPE theo từng phương pháp (%): {avg_mape}",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Backtest 23/7 so sánh 4 phương pháp ước lượng Burn-Rate trên dữ liệu UIT 2452xxxx."
    )
    parser.add_argument("--seed", type=int, default=221, help="Seed cố định (mặc định: 221).")
    parser.add_argument(
        "--csv-path",
        type=Path,
        default=DEFAULT_CSV_PATH,
        help="Đường dẫn tới uit_student_expenses_dataset.csv.",
    )
    parser.add_argument(
        "--reference-date",
        type=date.fromisoformat,
        default=DEFAULT_REFERENCE_DATE,
        help="Ngày kết thúc cửa sổ 30 ngày (YYYY-MM-DD, mặc định: 2026-11-23).",
    )
    args = parser.parse_args()

    rows = evaluate_backtest(
        csv_path=args.csv_path,
        reference_date=args.reference_date,
        seed=args.seed,
    )
    print(format_markdown_report(rows, reference_date=args.reference_date, seed=args.seed))


if __name__ == "__main__":
    main()
