"""Ngoại lệ Python thuần cho tầng Engine Analytics.

Tầng Engine không import Django/DRF nên báo lỗi đầu vào bằng exception chuẩn Python;
tầng Service sẽ bắt và dịch sang `DomainValidationException` (HTTP 400).
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence


class InvalidEngineInputError(ValueError):
    """Ngoại lệ báo dữ liệu đầu vào cho Engine vi phạm contract (sai kiểu, thiếu cột, giá trị vô lý).

    Vì sao:
        - Kế thừa `ValueError` của thư viện chuẩn để giữ Engine độc lập khỏi DRF/HTTP.
        - Thuộc tính `errors` giữ danh sách lỗi chi tiết từng dòng thay vì dừng ở lỗi đầu tiên,
          giúp bên gọi (Service/test) sửa hoặc báo đủ toàn bộ lỗi trong một lần.
    Input:   `errors` — danh sách dict có cấu trúc `{"row": int | None, "field": str, "message": str}`.
    Output:  Exception chứa `self.errors: list[dict[str, Any]]` và thông điệp tóm tắt tiếng Việt.
    Ví dụ:
        `InvalidEngineInputError([{"row": 0, "field": "amount", "message": "amount không hợp lệ"}])`
    """

    def __init__(
        self,
        errors: Sequence[Mapping[str, Any]],
        message: str | None = None,
    ) -> None:
        self.errors: list[dict[str, Any]] = [
            {
                "row": err.get("row"),
                "field": str(err.get("field", "unknown")),
                "message": str(err.get("message", "Dữ liệu không hợp lệ")),
            }
            for err in errors
        ]
        if message is None:
            preview = "; ".join(
                f"dòng {err['row']} [{err['field']}]: {err['message']}"
                if err["row"] is not None
                else f"[{err['field']}]: {err['message']}"
                for err in self.errors[:3]
            )
            extra = f" (và {len(self.errors) - 3} lỗi khác)" if len(self.errors) > 3 else ""
            message = f"Dữ liệu đầu vào engine không hợp lệ ({len(self.errors)} lỗi): {preview}{extra}"
        super().__init__(message)
