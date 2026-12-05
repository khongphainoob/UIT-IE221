"""Tải bộ dữ liệu ngân hàng thật Berka (PKDD'99) về CSV để huấn luyện mô hình rủi ro offline.

Nguồn: CTU Relational Learning Repository (https://relational.fel.cvut.cz/dataset/Financial),
truy cập công khai bằng tài khoản guest do chính repository công bố.

Chỉ xuất 2 bảng cần thiết:
- `loan.csv`: 682 khoản vay kèm nhãn `status` (A/C = trả tốt, B/D = vỡ nợ).
- `trans.csv`: toàn bộ giao dịch của 682 tài khoản có khoản vay.

Cách chạy (cần `pip install -r requirements-research.txt`):
    .venv/Scripts/python.exe -X utf8 scripts/research/berka_export.py
"""
from __future__ import annotations

import csv
from pathlib import Path

import pymysql

OUT_DIR = Path(__file__).resolve().parents[2] / "data" / "external" / "berka"
CONN = dict(
    host="relational.fel.cvut.cz",
    port=3306,
    user="guest",
    password="ctu-relational",  # Tài khoản công khai của repository, không phải bí mật.
    database="financial",
    connect_timeout=30,
)

LOAN_SQL = "SELECT loan_id, account_id, date, amount, duration, payments, status FROM loan ORDER BY loan_id"
TRANS_SQL = (
    "SELECT trans_id, account_id, date, type, operation, amount, balance, k_symbol "
    "FROM trans WHERE account_id IN ({ids}) ORDER BY account_id, date, trans_id"
)
# Server giới hạn thời gian mỗi câu lệnh (max_statement_time), nên lấy giao dịch theo từng lô tài khoản.
BATCH_SIZE = 40


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with pymysql.connect(**CONN) as conn, conn.cursor() as cur:
        cur.execute(LOAN_SQL)
        loan_header = [d[0] for d in cur.description]
        loans = cur.fetchall()
        with (OUT_DIR / "loan.csv").open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(loan_header)
            writer.writerows(loans)
        print(f"loan.csv: {len(loans)} dòng")

        account_ids = sorted({row[1] for row in loans})
        total = 0
        with (OUT_DIR / "trans.csv").open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            for start in range(0, len(account_ids), BATCH_SIZE):
                batch = account_ids[start : start + BATCH_SIZE]
                cur.execute(TRANS_SQL.format(ids=",".join(str(int(a)) for a in batch)))
                if start == 0:
                    writer.writerow([d[0] for d in cur.description])
                rows = cur.fetchall()
                writer.writerows(rows)
                total += len(rows)
        print(f"trans.csv: {total} dòng của {len(account_ids)} tài khoản -> {OUT_DIR}")


if __name__ == "__main__":
    main()
