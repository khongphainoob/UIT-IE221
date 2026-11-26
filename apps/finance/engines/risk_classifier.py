"""Chiến lược khuyến nghị tiết kiệm cho sinh viên (`SavingStrategy` — Strategy Pattern).

Lưu ý kiến trúc (quyết định D2, W4.03):
    Lớp `RiskClassifier` cũ sử dụng `RandomForestClassifier` và `MLPClassifier`
    không có script train/dữ liệu đánh giá nên đã được gỡ bỏ khỏi luồng chính.
    Nhãn rủi ro `SAFE` / `WARNING` / `HIGH_RISK_BROKE` hiện được suy ra minh bạch
    từ `FinancialHealthScorer` (`health_score.py`), còn file này chỉ giữ phần
    Strategy Pattern (`SavingStrategy`) thuần Python.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class SavingStrategy(ABC):
    """Giao diện trừu tượng (Strategy Pattern) sinh khuyến nghị chi tiêu theo mức rủi ro.

    Vì sao dùng Strategy Pattern:
        Mỗi chế độ (`BalancedEarlyMonthStrategy` vs `EmergencyEndOfMonthStrategy`)
        có công thức tính trần chi tiêu riêng (`1.0x` so với `0.75x` hạn mức ngày)
        cùng danh sách hành động khác nhau, dễ kiểm thử đơn vị và mở rộng thêm chế độ
        mới mà không sửa các lớp cũ (Open/Closed Principle).
    """

    @abstractmethod
    def build_recommendation(
        self, safe_daily_allowance: float, non_essential_pct: float
    ) -> dict[str, Any]:
        """Sinh cấu trúc khuyến nghị gồm `strategy_mode`, `title`, `recommended_daily_cap`, `action_items`."""
        raise NotImplementedError


class BalancedEarlyMonthStrategy(SavingStrategy):
    """Chiến lược phân bổ cân bằng (khi điểm sức khỏe tài chính ở mức SAFE >= 75)."""

    def build_recommendation(
        self, safe_daily_allowance: float, non_essential_pct: float
    ) -> dict[str, Any]:
        cap = max(round(safe_daily_allowance), 0)
        return {
            "strategy_mode": "BALANCED_ALLOCATION",
            "title": "Chế độ Chi tiêu Cân bằng (Quy tắc 50/30/20 Sinh viên)",
            "recommended_daily_cap": cap,
            "action_items": [
                f"Duy trì hạn mức chi tiêu biến đổi dưới {cap:,} VNĐ/ngày.",
                f"Tỷ trọng giải trí/không thiết yếu hiện tại là {non_essential_pct:.1f}% (mức khuyến nghị <= 30%).",
                "Ưu tiên trích trước khoản tiền phòng KTX và gói cước 4G đầu tháng.",
            ],
        }


class EmergencyEndOfMonthStrategy(SavingStrategy):
    """Chiến lược tiết kiệm khẩn cấp (khi điểm sức khỏe ở mức WARNING hoặc HIGH_RISK_BROKE < 75)."""

    EMERGENCY_CAP_FACTOR = 0.75

    def build_recommendation(
        self, safe_daily_allowance: float, non_essential_pct: float
    ) -> dict[str, Any]:
        strict_cap = max(round(safe_daily_allowance * self.EMERGENCY_CAP_FACTOR), 0)
        return {
            "strategy_mode": "EMERGENCY_SURVIVAL",
            "title": "Chế độ Tiết kiệm Khẩn cấp Cuối tháng (Siết chi không thiết yếu)",
            "recommended_daily_cap": strict_cap,
            "action_items": [
                f"Giới hạn chi ăn uống thiết yếu tối đa {strict_cap:,} VNĐ/ngày (bằng 75% hạn mức chuẩn).",
                f"Tạm dừng chi tiêu Giải trí/Trà sữa (đang chiếm {non_essential_pct:.1f}% tổng chi tháng).",
                "Ưu tiên đi xe buýt/Metro thay cho xe công nghệ để bảo toàn số dư ví tới cuối tháng.",
            ],
        }
