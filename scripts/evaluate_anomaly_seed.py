"""Đánh giá Precision / Recall của `SpendingAnomalyDetector` trên 18 nhãn `INTENTIONAL_ANOMALY` của dataset seed.

Cách chạy (Windows PowerShell):
    .\\.venv\\Scripts\\python.exe -X utf8 scripts/evaluate_anomaly_seed.py
"""
from __future__ import annotations

import argparse
import csv
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from apps.finance.engines.anomaly_engine import SpendingAnomalyDetector
from apps.finance.engines.contracts import VN_TZ

DEFAULT_CSV_PATH = ROOT_DIR / "data" / "uit_student_expenses_dataset.csv"
DEFAULT_REFERENCE_DATE = date(2026, 11, 23)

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


def evaluate_seed_anomalies(
    csv_path: Path, reference_date: date
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    now_dt = datetime(
        reference_date.year, reference_date.month, reference_date.day, 12, 0, tzinfo=VN_TZ
    )
    by_student: dict[str, list[dict[str, Any]]] = {}
    meta_by_id: dict[str, dict[str, Any]] = {}

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        for idx, row in enumerate(csv.DictReader(handle)):
            if row["transaction_type"] != "EXPENSE":
                continue
            sc = str(row["student_code"]).strip()
            day_off = int(row["day_offset"])
            hour, minute = int(row["hour"]), int(row["minute"])
            if row["force_current_month"] == "1":
                tx_dt = _current_month_ts(now_dt, day_off, hour, minute)
            else:
                tx_dt = (now_dt - timedelta(days=day_off)).replace(
                    hour=hour, minute=minute, second=0, microsecond=0
                )
            tx_id = f"{sc}-{idx}"
            cat_name = (row["category_name"] or "").strip() or "UNCATEGORIZED"
            by_student.setdefault(sc, []).append(
                {
                    "id": tx_id,
                    "amount": Decimal(str(row["amount_vnd"])),
                    "transaction_date": tx_dt,
                    "category_id": cat_name,
                    "category__name": cat_name,
                    "category__is_essential": row["is_essential"] == "1",
                    "note": row["note"],
                }
            )
            meta_by_id[tx_id] = {
                "student_code": sc,
                "amount_vnd": int(row["amount_vnd"]),
                "category_name": cat_name,
                "scenario_tag": row["scenario_tag"],
                "note": row["note"],
            }

    per_student_rows: list[dict[str, Any]] = []
    false_positives: list[dict[str, Any]] = []
    false_negatives: list[dict[str, Any]] = []

    for sc in sorted(by_student):
        records = by_student[sc]
        fixed_cats = FIXED_CATEGORIES_BY_STUDENT.get(
            sc, frozenset({"Tiền phòng KTX & Điện nước"})
        )
        detector = SpendingAnomalyDetector(
            reference_date=reference_date,
            tz=VN_TZ,
            fixed_category_ids=fixed_cats,
        )
        res = detector.analyze(records)

        flagged_map = {f.id: f for f in res.anomalies}
        truth_ids = {
            rec["id"]
            for rec in records
            if meta_by_id[rec["id"]]["scenario_tag"] == "INTENTIONAL_ANOMALY"
        }
        flagged_ids = set(flagged_map.keys())

        tp = len(flagged_ids & truth_ids)
        fp_ids = sorted(flagged_ids - truth_ids)
        fn_ids = sorted(truth_ids - flagged_ids)

        precision = tp / len(flagged_ids) if flagged_ids else 1.0
        recall = tp / len(truth_ids) if truth_ids else 1.0

        per_student_rows.append(
            {
                "student_code": sc,
                "n_expense": len(records),
                "n_analyzed_variable": res.total_analyzed,
                "n_truth": len(truth_ids),
                "n_flagged": len(flagged_ids),
                "tp": tp,
                "fp": len(fp_ids),
                "fn": len(fn_ids),
                "precision": precision,
                "recall": recall,
            }
        )

        for tx_id in fp_ids:
            f = flagged_map[tx_id]
            false_positives.append(
                {
                    "student_code": sc,
                    "id": tx_id,
                    "scenario_tag": meta_by_id[tx_id]["scenario_tag"],
                    "amount": int(f.amount),
                    "category": f.category,
                    "robust_z": f.robust_z,
                    "reason": f.reason,
                    "note": meta_by_id[tx_id]["note"],
                }
            )
        for tx_id in fn_ids:
            false_negatives.append(
                {
                    "student_code": sc,
                    "id": tx_id,
                    "amount": meta_by_id[tx_id]["amount_vnd"],
                    "category": meta_by_id[tx_id]["category_name"],
                    "note": meta_by_id[tx_id]["note"],
                }
            )

    return per_student_rows, false_positives, false_negatives


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Đánh giá Precision/Recall của SpendingAnomalyDetector trên seed CSV."
    )
    parser.add_argument("--csv-path", type=Path, default=DEFAULT_CSV_PATH)
    parser.add_argument(
        "--reference-date", type=date.fromisoformat, default=DEFAULT_REFERENCE_DATE
    )
    args = parser.parse_args()

    rows, fps, fns = evaluate_seed_anomalies(args.csv_path, args.reference_date)

    print(f"Đánh giá SpendingAnomalyDetector trên seed (reference_date={args.reference_date.isoformat()})")
    print()
    print("| SV | EXPENSE | Biến đổi xét | Nhãn thật | Cờ hệ thống | TP | FP | FN | Precision | Recall |")
    print("| :-- | --: | --: | --: | --: | --: | --: | --: | --: | --: |")
    for r in rows:
        print(
            f"| {r['student_code']} | {r['n_expense']} | {r['n_analyzed_variable']} "
            f"| {r['n_truth']} | {r['n_flagged']} | {r['tp']} | {r['fp']} | {r['fn']} "
            f"| {r['precision']:.3f} | {r['recall']:.3f} |"
        )

    tot_tp = sum(r["tp"] for r in rows)
    tot_fp = sum(r["fp"] for r in rows)
    tot_fn = sum(r["fn"] for r in rows)
    tot_truth = sum(r["n_truth"] for r in rows)
    tot_flagged = sum(r["n_flagged"] for r in rows)
    tot_prec = tot_tp / tot_flagged if tot_flagged else 0.0
    tot_rec = tot_tp / tot_truth if tot_truth else 0.0
    f1 = (2 * tot_prec * tot_rec / (tot_prec + tot_rec)) if (tot_prec + tot_rec) else 0.0

    print(
        f"| **Tổng (6 SV)** | **{sum(r['n_expense'] for r in rows)}** "
        f"| **{sum(r['n_analyzed_variable'] for r in rows)}** | **{tot_truth}** "
        f"| **{tot_flagged}** | **{tot_tp}** | **{tot_fp}** | **{tot_fn}** "
        f"| **{tot_prec:.4f}** | **{tot_rec:.4f}** |"
    )
    print()
    print(f"Precision = {tot_prec:.4f} ({tot_tp}/{tot_flagged}), Recall = {tot_rec:.4f} ({tot_tp}/{tot_truth}), F1 = {f1:.4f}")

    print("\n### Danh sách cờ sai (False Positives):")
    if not fps:
        print("- Không có.")
    for item in fps:
        print(
            f"- [{item['student_code']}] {item['id']} ({item['scenario_tag']}, {item['amount']:,}đ, "
            f"M={item['robust_z']}): {item['reason']} | note='{item['note']}'"
        )

    print("\n### Danh sách bỏ sót (False Negatives):")
    if not fns:
        print("- Không có.")
    for item in fns:
        print(f"- [{item['student_code']}] {item['id']} ({item['amount']:,}đ): {item['note']}")


if __name__ == "__main__":
    main()
