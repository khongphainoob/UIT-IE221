"""Bộ xuất báo cáo chi tiêu CSV và Excel áp dụng Strategy Pattern (thuần Python).

File này độc lập hoàn toàn với Django/DRF (`tests/engines/test_engine_isolation.py`
kiểm tra bằng AST). Cả hai chiến lược `CSVReportExporter` và `ExcelReportExporter`
đều override `generate()` từ `BaseReportExporter` và đi qua `sanitize_spreadsheet_cell()`
để chống lỗ hổng CSV/Excel Formula Injection (CS14).
"""
from __future__ import annotations

import csv
import io
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Final

from openpyxl import Workbook

from apps.finance.engines.contracts import VN_TZ

# Các ký tự mở đầu khiến Excel/Calc hiểu nội dung ô là công thức thực thi (CS14).
FORMULA_INJECTION_PREFIXES: Final[tuple[str, ...]] = ("=", "+", "-", "@", "\t", "\r")


def sanitize_spreadsheet_cell(value: Any) -> str:
    """Làm sạch ô văn bản để vô hiệu hóa CSV/Excel Formula Injection.

    Vì sao:  Nếu ghi chú của người dùng bắt đầu bằng `=`, `+`, `-`, `@`, `\\t`, `\\r`
             (vd `=HYPERLINK("http://evil.example","Bấm vào")`), Excel/LibreOffice
             có thể thực thi thành link độc hoặc lệnh DDE khi mở file.
    Quy tắc: Ép `None -> ""` và mọi giá trị văn bản sang `str`; nếu ký tự đầu thuộc
             `FORMULA_INJECTION_PREFIXES` thì chèn tiền tố `'` ở đầu để buộc phần mềm
             bảng tính hiểu là chuỗi văn bản thuần túy.
    Input:   `value` — giá trị thô của ô cần ghi.
    Output:  Chuỗi an toàn đã chèn `'` khi cần (trả chuỗi nguyên vẹn nếu an toàn).
    Giới hạn: Chỉ áp dụng cho ô chữ; cột số tiền ghi dưới dạng số `int` VNĐ tách riêng.
    Ví dụ:   `=HYPERLINK("http://x","Bấm")` -> `'=HYPERLINK("http://x","Bấm")`.
    """
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in FORMULA_INJECTION_PREFIXES:
        return f"'{text}"
    return text


def _round_vnd_int(value: Any) -> int:
    """Làm tròn số tiền VNĐ bằng `Decimal(ROUND_HALF_UP)` sang số nguyên đồng."""
    if value is None or value == "":
        return 0
    dec_val = value if isinstance(value, Decimal) else Decimal(str(value))
    return int(dec_val.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _format_tx_date(value: Any) -> str:
    """Định dạng thời gian giao dịch sang giờ Việt Nam (`VN_TZ`) ổn định."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        dt = value.astimezone(VN_TZ) if value.tzinfo is not None else value
        return dt.strftime("%Y-%m-%d %H:%M")
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    return str(value)


class BaseReportExporter(ABC):
    """Lớp cơ sở trừu tượng cho bộ xuất báo cáo tài chính sinh viên (Strategy Pattern)."""

    content_type: str
    file_extension: str

    def __init__(
        self,
        transactions: Sequence[Mapping[str, Any]] | None,
        summary: Mapping[str, Any] | None,
    ) -> None:
        self._transactions: list[dict[str, Any]] = [
            dict(row) for row in (transactions or [])
        ]
        self._summary: dict[str, Any] = dict(summary or {})

    @abstractmethod
    def generate(self) -> bytes:
        """Phương thức đa hình `generate()` tạo nội dung file nhị phân (CSV hoặc Excel)."""
        raise NotImplementedError


class CSVReportExporter(BaseReportExporter):
    """Xuất báo cáo giao dịch chi tiêu ra định dạng CSV (`utf-8-sig` BOM hỗ trợ Tiếng Việt).

    Vì sao dùng `utf-8-sig`: Excel trên Windows dựa vào byte order mark (BOM)
    ở đầu file để nhận diện UTF-8, tránh lỗi font tiếng Việt.
    Input:   Danh sách giao dịch `transactions` và từ điển tóm tắt `summary`.
    Output:  `bytes` CSV có dòng tiêu đề và các dòng giao dịch đã qua `sanitize_spreadsheet_cell`.
    Giới hạn: Định dạng CSV chỉ chứa một bảng phẳng các giao dịch trong khoảng lọc.
    Ví dụ:   Ghi chú `=SUM(1,2)` được ghi thành `'=SUM(1,2)`.
    """

    content_type = "text/csv; charset=utf-8"
    file_extension = "csv"

    def generate(self) -> bytes:
        """Sinh nội dung CSV UTF-8 (có BOM) với mọi ô văn bản đã chống formula injection."""
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "Mã Giao Dịch",
                "Ngày Giao Dịch",
                "Danh Mục",
                "Thiết Yếu",
                "Ví Thanh Toán",
                "Số Tiền (VNĐ)",
                "Bất Thường (Anomaly)",
                "Ghi Chú",
            ]
        )
        for tx in self._transactions:
            is_essential = bool(tx.get("category__is_essential", True))
            writer.writerow(
                [
                    sanitize_spreadsheet_cell(tx.get("id", "")),
                    sanitize_spreadsheet_cell(_format_tx_date(tx.get("transaction_date"))),
                    sanitize_spreadsheet_cell(tx.get("category__name") or "Chưa phân loại"),
                    sanitize_spreadsheet_cell("Có" if is_essential else "Không"),
                    sanitize_spreadsheet_cell(tx.get("wallet__name") or ""),
                    _round_vnd_int(tx.get("amount", 0)),
                    sanitize_spreadsheet_cell(
                        "BẤT THƯỜNG" if tx.get("is_anomaly") else "Bình thường"
                    ),
                    sanitize_spreadsheet_cell(tx.get("note", "")),
                ]
            )
        return buffer.getvalue().encode("utf-8-sig")


class ExcelReportExporter(BaseReportExporter):
    """Xuất báo cáo chi tiêu ra Microsoft Excel (`.xlsx`) gồm 2 sheet: `GiaoDich` và `TongHop`.

    Vì sao tách 2 sheet: Giúp sinh viên vừa đối chiếu từng khoản chi tiết ở `GiaoDich`,
    vừa xem nhanh bức tranh tổng hợp (chi thiết yếu/không thiết yếu, burn-rate,
    health score, phiên bản engine) ở `TongHop` trên cùng một workbook.
    Input:   Danh sách giao dịch `transactions` và từ điển `summary`.
    Output:  `bytes` của file `.xlsx` hợp lệ đọc được bằng `openpyxl`.
    Giới hạn: Mọi ô văn bản đi qua `sanitize_spreadsheet_cell`; số tiền là `int` VNĐ.
    Ví dụ:   `wb.sheetnames == ["GiaoDich", "TongHop"]`.
    """

    content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    file_extension = "xlsx"

    def generate(self) -> bytes:
        """Sinh file Excel `.xlsx` 2 sheet (`GiaoDich` và `TongHop`) an toàn trước formula injection."""
        wb = Workbook()

        # Sheet 1: GiaoDich (bảng giao dịch chi tiết trong khoảng ngày đã chọn)
        ws_tx = wb.active
        ws_tx.title = "GiaoDich"
        ws_tx.append(
            [
                "Mã Giao Dịch",
                "Ngày Giao Dịch",
                "Danh Mục",
                "Thiết Yếu",
                "Ví Thanh Toán",
                "Số Tiền (VNĐ)",
                "Bất Thường (Anomaly)",
                "Ghi Chú",
            ]
        )
        for tx in self._transactions:
            is_essential = bool(tx.get("category__is_essential", True))
            ws_tx.append(
                [
                    sanitize_spreadsheet_cell(tx.get("id", "")),
                    sanitize_spreadsheet_cell(_format_tx_date(tx.get("transaction_date"))),
                    sanitize_spreadsheet_cell(tx.get("category__name") or "Chưa phân loại"),
                    sanitize_spreadsheet_cell("Thiết yếu" if is_essential else "Không thiết yếu"),
                    sanitize_spreadsheet_cell(tx.get("wallet__name") or ""),
                    _round_vnd_int(tx.get("amount", 0)),
                    sanitize_spreadsheet_cell(
                        "BẤT THƯỜNG" if tx.get("is_anomaly") else "Bình thường"
                    ),
                    sanitize_spreadsheet_cell(tx.get("note", "")),
                ]
            )

        # Sheet 2: TongHop (chỉ số tổng hợp, burn-rate, health score, version engine)
        ws_sum = wb.create_sheet(title="TongHop")
        ws_sum.append(["Chỉ Số Tổng Hợp", "Giá Trị"])
        summary_rows = [
            ("Mã sinh viên", sanitize_spreadsheet_cell(self._summary.get("student_code", ""))),
            ("Từ ngày", sanitize_spreadsheet_cell(self._summary.get("start_date", ""))),
            ("Đến ngày", sanitize_spreadsheet_cell(self._summary.get("end_date", ""))),
            ("Số giao dịch trong kỳ", int(self._summary.get("transaction_count", len(self._transactions)))),
            ("Tổng số dư ví (VNĐ)", _round_vnd_int(self._summary.get("current_balance", 0))),
            ("Tổng chi tiêu (VNĐ)", _round_vnd_int(self._summary.get("total_spent", 0))),
            ("Chi thiết yếu (VNĐ)", _round_vnd_int(self._summary.get("essential_spent", 0))),
            ("Chi không thiết yếu (VNĐ)", _round_vnd_int(self._summary.get("non_essential_spent", 0))),
            ("Tốc độ đốt tiền (VNĐ/ngày)", _round_vnd_int(self._summary.get("daily_burn_rate", 0))),
            (
                "Ngày dự kiến cạn ví",
                sanitize_spreadsheet_cell(self._summary.get("predicted_exhaustion_date") or "Không xác định"),
            ),
            (
                "Điểm Sức khỏe Tài chính (0-100)",
                self._summary.get("financial_health_score")
                if self._summary.get("financial_health_score") is not None
                else "",
            ),
            ("Mức rủi ro", sanitize_spreadsheet_cell(self._summary.get("risk_level", ""))),
            ("Phiên bản Engine", sanitize_spreadsheet_cell(self._summary.get("engine_version", ""))),
        ]
        for label, value in summary_rows:
            ws_sum.append([sanitize_spreadsheet_cell(label), value])

        output = io.BytesIO()
        wb.save(output)
        return output.getvalue()
