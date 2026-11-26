"""Lớp cơ sở trừu tượng `BaseFinancialAnalyzer` (ABC + Template Method + Stateless) cho Module 5.

File này định nghĩa:
1. `BaseFinancialAnalyzer(ABC, Generic[TResult])`: khung chuẩn mới cho W4.01–W4.04.
2. `LegacyAnalyzer(ABC)`: lớp chuyển tiếp tạm thời giữ nguyên hành vi cho 3 engine cũ
   (`BurnRateAnalyzer`, `AnomalyDetectionEngine`, `RiskClassifier`) trong lúc nâng cấp
   từng pha (sẽ xóa ở Pha 4 sau khi viết lại xong toàn bộ engine con).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from datetime import date, datetime, tzinfo
from typing import Any, ClassVar, Dict, Generic, List, Optional, TypeVar, final

import pandas as pd

from apps.finance.engines.contracts import AnalysisResult, VN_TZ
from apps.finance.engines.exceptions import InvalidEngineInputError
from apps.finance.engines.validation import DEFAULT_REQUIRED_COLUMNS, validate_transactions

TResult = TypeVar("TResult", bound=AnalysisResult)


class BaseFinancialAnalyzer(ABC, Generic[TResult]):
    """Lớp trừu tượng cơ sở (stateless) cho mọi Engine phân tích tài chính sinh viên.

    1. Vì sao dùng `ABC` và `@abstractmethod`:
       - Ép mọi engine con phải cài đặt đủ 4 bước (`preprocess`, `has_enough_data`,
         `insufficient_result`, `compute`).
       - Không thể khởi tạo trực tiếp `BaseFinancialAnalyzer` hoặc lớp con thiếu hook
         (`TypeError` ngay lúc gọi constructor).

    2. Vì sao `analyze()` cố định thứ tự (Template Method + `@final`):
       - Quy trình chuẩn luôn đi qua:
         `validate_transactions -> preprocess -> has_enough_data -> insufficient_result / compute`.
       - Lớp con KHÔNG được override `analyze()`: nhờ vậy không engine nào có thể "quên"
         bước kiểm tra hợp lệ hay bỏ qua kiểm tra thiếu dữ liệu (khắc phục lỗi G6 của bản cũ
         khi chỉ 1 giao dịch vẫn suy đoán ngày cạn ví).

    3. Vì sao Engine được thiết kế stateless (không giữ dữ liệu giữa các lần gọi):
       - Cấu hình (`reference_date`, `tz`, các ngưỡng) truyền qua constructor; dữ liệu giao dịch
         truyền vào `analyze(records)`. Không lưu `_raw_data`, `_is_preprocessed`, `_last_report`.
       - Nhờ vậy: một đối tượng engine dùng lại được cho nhiều tập dữ liệu, an toàn đa luồng,
         viết unit test đơn giản và đảm bảo tính tái lập (cùng input + cùng `reference_date`
         -> cùng output).

    Input:   `reference_date` (bắt buộc, keyword-only, kiểu `date`) và `tz` (mặc định `VN_TZ`).
    Output:  `analyze()` trả về `TResult` (lớp con của `AnalysisResult` bất biến);
             `export_report(result)` chuẩn hóa thành `dict` an toàn JSON.
    """

    name: ClassVar[str] = "base_financial_analyzer"
    version: ClassVar[str] = "1.0.0"
    required_columns: ClassVar[frozenset[str]] = DEFAULT_REQUIRED_COLUMNS

    def __init__(self, *, reference_date: date, tz: tzinfo = VN_TZ) -> None:
        # Chặn datetime (vì datetime kế thừa date) để tránh nhầm ngày với mốc giờ trong hợp đồng.
        if isinstance(reference_date, datetime) or not isinstance(reference_date, date):
            raise InvalidEngineInputError(
                [
                    {
                        "row": None,
                        "field": "reference_date",
                        "message": "reference_date phải là datetime.date (không nhận datetime).",
                    }
                ]
            )
        self._reference_date: date = reference_date
        self._tz: tzinfo = tz

    @property
    def reference_date(self) -> date:
        """Ngày tham chiếu dùng để xác định cửa sổ phân tích (read-only)."""
        return self._reference_date

    @property
    def tz(self) -> tzinfo:
        """Múi giờ chuẩn dùng để quy đổi mốc thời gian giao dịch (read-only)."""
        return self._tz

    @staticmethod
    def get_validation_warnings(df: pd.DataFrame) -> tuple[str, ...]:
        """Trích xuất các cảnh báo phát sinh ở bước `validate_transactions` để gắn vào `EngineMeta`."""
        return tuple(df.attrs.get("validation_warnings", ()))

    @final
    def analyze(self, records: Sequence[Mapping[str, Any]] | pd.DataFrame) -> TResult:
        """Template Method cố định pipeline phân tích; lớp con không được override."""
        df = validate_transactions(records, self.required_columns, tz=self._tz)
        validation_warnings = tuple(df.attrs.get("validation_warnings", ()))
        df = self.preprocess(df)
        # Một số phép lọc/tạo DataFrame mới trong preprocess() có thể làm rơi .attrs.
        if validation_warnings and not df.attrs.get("validation_warnings"):
            df.attrs["validation_warnings"] = validation_warnings

        if not self.has_enough_data(df):
            return self.insufficient_result(df)
        return self.compute(df)

    def export_report(self, result: TResult) -> dict[str, Any]:
        """Chuẩn hóa kết quả phân tích thành dict JSON-safe dùng chung cho API, export và log."""
        return result.to_dict()

    @abstractmethod
    def preprocess(self, df: pd.DataFrame) -> pd.DataFrame:
        """Tiền xử lý đặc trưng riêng của từng Engine trên DataFrame đã qua validation."""
        raise NotImplementedError

    @abstractmethod
    def has_enough_data(self, df: pd.DataFrame) -> bool:
        """Kiểm tra ngưỡng dữ liệu tối thiểu để kết luận có ý nghĩa."""
        raise NotImplementedError

    @abstractmethod
    def insufficient_result(self, df: pd.DataFrame) -> TResult:
        """Trả kết quả tường minh (`status=INSUFFICIENT_DATA`) khi chưa đủ dữ liệu."""
        raise NotImplementedError

    @abstractmethod
    def compute(self, df: pd.DataFrame) -> TResult:
        """Thực thi phép tính chính sau khi đã vượt qua validation và kiểm tra ngưỡng dữ liệu."""
        raise NotImplementedError


class LegacyAnalyzer(ABC):
    """Lớp cơ sở cũ (stateful) giữ lại tạm thời trong Pha 1 để không làm gãy 3 engine cũ và caller.

    Vì sao tồn tại: Pha 1 chỉ dựng khung `BaseFinancialAnalyzer` và contract; việc viết lại
    từng engine con diễn ra ở Pha 2 (`BurnRateForecaster`) và Pha 3 (`SpendingAnomalyDetector`,
    `FinancialHealthScorer`). Lớp này sẽ bị gỡ ở Pha 4 khi không còn engine nào kế thừa.
    """

    def __init__(self, raw_transactions: List[Dict[str, Any]]):
        self._raw_data: List[Dict[str, Any]] = raw_transactions or []
        self._dataframe: pd.DataFrame = pd.DataFrame()
        self._is_preprocessed: bool = False
        self._last_report: Dict[str, Any] = {}

    @property
    def dataframe(self) -> pd.DataFrame:
        """Bản sao phòng thủ của DataFrame nội bộ."""
        return self._dataframe.copy()

    @property
    def is_preprocessed(self) -> bool:
        """Kiểm tra `preprocess()` đã chạy hay chưa."""
        return self._is_preprocessed

    @abstractmethod
    def preprocess(self) -> pd.DataFrame:
        """Chuẩn hóa dữ liệu thô sang Pandas DataFrame (interface cũ)."""
        raise NotImplementedError

    @abstractmethod
    def execute_analysis(self) -> Dict[str, Any]:
        """Thực thi phân tích và trả về dictionary (interface cũ)."""
        raise NotImplementedError

    def analyze(self, dataframe: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
        """Phiên bản cũ của `analyze(dataframe)`."""
        if dataframe is not None:
            self._dataframe = dataframe.copy()
            self._is_preprocessed = True
        elif not self._is_preprocessed:
            self.preprocess()
        self._last_report = self.execute_analysis()
        return self._last_report

    def export_report(self) -> Dict[str, Any]:
        """Phiên bản cũ của `export_report()`."""
        if not self._last_report:
            return self.run()
        return self._last_report

    def run_inference(self) -> Dict[str, Any]:
        """Phiên bản cũ của `run_inference()`."""
        if not self._is_preprocessed:
            self.preprocess()
        self._last_report = self.execute_analysis()
        return self._last_report

    def run(self) -> Dict[str, Any]:
        """Alias ngắn gọn cho `run_inference()`."""
        return self.run_inference()
