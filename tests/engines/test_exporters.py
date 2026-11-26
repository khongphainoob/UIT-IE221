"""Unit test thuần Python cho `exporters.py` (không dùng DB)."""
from __future__ import annotations

import csv
import io
from datetime import datetime
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from apps.finance.engines.contracts import VN_TZ
from apps.finance.engines.exporters import (
    CSVReportExporter,
    ExcelReportExporter,
    sanitize_spreadsheet_cell,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('=HYPERLINK("http://evil.example","Click")', '\'=HYPERLINK("http://evil.example","Click")'),
        ("+1+1", "'+1+1"),
        ("-100", "'-100"),
        ("@SUM(A1:A2)", "'@SUM(A1:A2)"),
        ("\tcmd", "'\tcmd"),
        ("\rcmd", "'\rcmd"),
        ("Cơm tấm sườn bì", "Cơm tấm sườn bì"),
        ("", ""),
        (None, ""),
    ],
)
def test_sanitize_spreadsheet_cell_neutralizes_formula_prefixes(raw, expected):
    assert sanitize_spreadsheet_cell(raw) == expected


def test_csv_exporter_utf8_bom_and_formula_injection():
    records = [
        {
            "id": "tx-1",
            "transaction_date": datetime(2026, 11, 20, 6, 30, tzinfo=VN_TZ),
            "category__name": "Ăn uống Làng Đại học",
            "category__is_essential": True,
            "wallet__name": "Ví Tiền Mặt",
            "amount": Decimal("45000.00"),
            "is_anomaly": False,
            "note": '=HYPERLINK("http://evil.example","Bấm")',
        },
        {
            "id": "=CMD",
            "transaction_date": datetime(2026, 11, 21, 12, 0, tzinfo=VN_TZ),
            "category__name": "+Giải trí",
            "category__is_essential": False,
            "wallet__name": "-MoMo",
            "amount": Decimal("250000.00"),
            "is_anomaly": True,
            "note": "@SUM(1,2)",
        },
    ]
    raw_bytes = CSVReportExporter(records, {"total_spent": 295000}).generate()
    assert raw_bytes.startswith(b"\xef\xbb\xbf")

    decoded = raw_bytes.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(decoded)))
    assert len(rows) == 3
    assert rows[1][0] == "tx-1"
    assert rows[1][1] == "2026-11-20 06:30"
    assert rows[1][5] == "45000"
    assert rows[1][7] == '\'=HYPERLINK("http://evil.example","Bấm")'

    assert rows[2][0] == "'=CMD"
    assert rows[2][2] == "'+Giải trí"
    assert rows[2][4] == "'-MoMo"
    assert rows[2][7] == "'@SUM(1,2)"


def test_excel_exporter_two_sheets_and_formula_injection():
    records = [
        {
            "id": "tx-xlsx-1",
            "transaction_date": datetime(2026, 11, 22, 18, 15, tzinfo=VN_TZ),
            "category__name": "Ăn uống",
            "category__is_essential": True,
            "wallet__name": "Ví MoMo",
            "amount": Decimal("52000.00"),
            "is_anomaly": False,
            "note": '=HYPERLINK("http://evil.example","Click")',
        }
    ]
    summary = {
        "student_code": "24520001",
        "start_date": "2026-11-01",
        "end_date": "2026-11-23",
        "transaction_count": 1,
        "current_balance": 1500000,
        "total_spent": 52000,
        "essential_spent": 52000,
        "non_essential_spent": 0,
        "daily_burn_rate": 45000,
        "predicted_exhaustion_date": "2026-12-20",
        "financial_health_score": 82,
        "risk_level": "SAFE",
        "engine_version": "2.0.0/2.0.0",
    }
    raw_bytes = ExcelReportExporter(records, summary).generate()
    wb = load_workbook(io.BytesIO(raw_bytes))

    assert wb.sheetnames == ["GiaoDich", "TongHop"]

    ws_tx = wb["GiaoDich"]
    tx_rows = list(ws_tx.iter_rows(values_only=True))
    assert len(tx_rows) == 2
    assert tx_rows[1][0] == "tx-xlsx-1"
    assert tx_rows[1][5] == 52000
    assert tx_rows[1][7] == '\'=HYPERLINK("http://evil.example","Click")'

    ws_sum = wb["TongHop"]
    sum_map = {row[0]: row[1] for row in ws_sum.iter_rows(min_row=2, values_only=True)}
    assert sum_map["Mã sinh viên"] == "24520001"
    assert sum_map["Tổng chi tiêu (VNĐ)"] == 52000
    assert sum_map["Điểm Sức khỏe Tài chính (0-100)"] == 82
    assert sum_map["Mức rủi ro"] == "SAFE"
    assert sum_map["Phiên bản Engine"] == "2.0.0/2.0.0"
