# Contract Dữ Liệu Module 5 — Analytics Engine

> **Phạm vi**: Giao ước đầu vào, đầu ra, trạng thái và phiên bản giữa tầng Service (`apps/finance/services/`) và các Engine phân tích thuần Python (`apps/finance/engines/`).
> **Trạng thái**: **Hoàn chỉnh toàn bộ (W4.01–W4.04)**. Mọi ví dụ JSON dưới đây đều trích từ output chạy code thật trên SV `24520001` tại `reference_date = 2026-11-23`.

---

## 1. Nguyên tắc thiết kế contract

1. **Độc lập Django / HTTP**: Engine chỉ nhận `Sequence[Mapping]` hoặc `pandas.DataFrame` cùng các tham số nguyên thủy/`Decimal`/`date`/`tzinfo`; trả về dataclass bất biến (`@dataclass(frozen=True, slots=True)`). Toàn bộ `apps/finance/engines/` không import `django` hay `rest_framework` (được kiểm chứng tự động bằng AST trong [test_engine_isolation.py](../tests/engines/test_engine_isolation.py#L17)).
2. **Tái lập được (Deterministic)**: Engine không bao giờ tự gọi `date.today()` hay `timezone.now()`. Mọi engine kế thừa `BaseFinancialAnalyzer` đều bắt buộc nhận `reference_date: date` (keyword-only) và `tz: tzinfo = VN_TZ` (`Asia/Ho_Chi_Minh`).
3. **Biên tiền tệ rõ ràng**: Repository/Service dùng `Decimal`; Engine chuyển sang `float64` để tính toán thống kê; mọi giá trị tiền `Decimal` khi xuất JSON qua `to_dict()` đều được làm tròn tới đồng nguyên (`ROUND_HALF_UP`, VNĐ không có xu). Không dùng `float` để cộng trừ số dư ví.
4. **Phân biệt "chưa có dữ liệu" và "dữ liệu hỏng"**:
   - Tập đầu vào rỗng (`[]` hoặc `DataFrame` 0 dòng) **là hợp lệ** -> đi qua pipeline và trả về `status = INSUFFICIENT_DATA`.
   - Dữ liệu sai kiểu, thiếu cột bắt buộc, `amount <= 0`, `NaN`/`Inf`, ngày không parse được hoặc `id` trùng -> ném `InvalidEngineInputError` liệt kê đủ tất cả dòng/trường lỗi.

---

## 2. Contract đầu vào chung (`TransactionRecord` & `validate_transactions`)

Định nghĩa tại [apps/finance/engines/validation.py](../apps/finance/engines/validation.py#L69).

| Cột | Kiểu đầu vào chấp nhận | Kiểu sau validate | Bắt buộc mặc định | Quy tắc kiểm tra & chuẩn hóa |
| :--- | :--- | :--- | :---: | :--- |
| `id` | `str` / `UUID` / `int` | `str` | ✓ | Không rỗng sau `.strip()`, không phải `bool`/NaN, **không trùng lặp** giữa các dòng trong cùng batch. |
| `amount` | `Decimal` / `int` / `float` / numeric `str` | `float64` | ✓ | Từ chối `bool`, `NaN`, `Inf`, chuỗi không ép được số, và giá trị `<= 0`. |
| `transaction_date` | Aware `datetime` / naive `datetime` / `date` / chuỗi ISO | `datetime64[ns, tz]` | ✓ | Từ chối số rời rạc (`int`/`float`), `bool`, chuỗi rỗng, ngày sai (`"2026-13-40"`). Naive -> gán múi giờ `tz` và thêm warning `"naive_datetime_assumed_local"`. Aware -> quy đổi `tz_convert(tz)`. |
| `category_id` | `str` / `UUID` / `None` | `str` | – | Nếu có cột và giá trị rỗng/`None` -> `"UNCATEGORIZED"`. |
| `category__name` | `str` / `None` | `str` | – | Nếu có cột và giá trị rỗng/`None` -> `"UNCATEGORIZED"`. |
| `category__is_essential` | `bool` / `None` | `bool` | – | Nếu có cột và thiếu giá trị -> gán `True` (giả định thận trọng) + warning `"missing_is_essential_assumed_true"`. |
| `is_fixed` | `bool` | `bool` | – | Cột tùy chọn do Service/preprocessing đánh dấu từ danh mục `RecurringBill`. |
| `is_anomaly` | `bool` | `bool` | – | Cột tùy chọn dùng cho `FinancialHealthScorer`. |

---

## 3. Contract đầu ra chung

Định nghĩa tại [apps/finance/engines/contracts.py](../apps/finance/engines/contracts.py#L20).

### 3.1. `AnalysisStatus(str, Enum)`

| Giá trị | Ý nghĩa nghiệp vụ |
| :--- | :--- |
| `OK` | Dữ liệu đủ điều kiện và kết quả tính toán hợp lệ. |
| `INSUFFICIENT_DATA` | Tập giao dịch rỗng hoặc chưa đạt số ngày/số mẫu tối thiểu để kết luận. |
| `ZERO_BURN` | Có dữ liệu quan sát nhưng chi tiêu biến đổi trong cửa sổ bằng 0. |
| `NON_POSITIVE_BALANCE` | Số dư khả dụng (`current_balance - pending_fixed_bills`) nhỏ hơn hoặc bằng 0. |

### 3.2. `EngineMeta` & `AnalysisResult`

```text
EngineMeta (frozen=True, slots=True)
├── engine: str                   # Mã định danh engine (vd: "burn_rate_forecaster")
├── version: str                  # SemVer của thuật toán/ngưỡng (vd: "2.0.0")
├── method: str                   # Phương pháp chính đã áp dụng
├── params: Mapping[str, Any]     # MappingProxyType bất biến chứa toàn bộ ngưỡng/tham số
├── reference_date: date          # Ngày tham chiếu (ISO YYYY-MM-DD khi serialize)
├── window_start: date | None     # Ngày bắt đầu cửa sổ quan sát thực tế
├── window_end: date | None       # Ngày kết thúc cửa sổ quan sát thực tế
├── n_input_rows: int             # Số dòng giao dịch đầu vào sau validate
└── warnings: tuple[str, ...]     # Danh sách mã cảnh báo (vd: "naive_datetime_assumed_local")

AnalysisResult (frozen=True, slots=True)
├── status: AnalysisStatus
├── meta: EngineMeta
└── to_dict() -> dict[str, Any]   # Đổi Enum->value, date/datetime->ISO, Decimal->int(VND)
```

---

## 4. Đặc tả từng Engine

### 4.1. `BurnRateForecaster` (triển khai ở Pha 2 — W4.02)

- **Lớp cha**: `BaseFinancialAnalyzer[BurnRateResult]` (`name = "burn_rate_forecaster"`, `version = "2.0.0"`).
- **Tham số constructor**:
  - `reference_date: date` (bắt buộc, keyword-only), `tz: tzinfo = VN_TZ`
  - `current_balance: Decimal` (bắt buộc, VNĐ)
  - `pending_fixed_bills: Decimal = Decimal("0")`
  - `fixed_category_ids: frozenset[str] = frozenset()`
  - `lookback_days: int = 30`, `safety_buffer: Decimal = Decimal("0")`
  - `min_days_observed: int = 7`, `min_active_days: int = 3`
- **Cột input**: `id`, `amount`, `transaction_date`; tùy chọn `category_id`, `is_fixed`.
- **Trường của `BurnRateResult(AnalysisResult)`**:

| Trường | Kiểu | Đơn vị | Cho phép `null` | Mô tả |
| :--- | :--- | :--- | :---: | :--- |
| `status`, `meta` | `AnalysisStatus`, `EngineMeta` | — | Không | Theo contract chung §3 |
| `current_balance` | `Decimal` -> `int` | VNĐ | Không | Tổng số dư ví hiện tại |
| `pending_fixed_bills` | `Decimal` -> `int` | VNĐ | Không | Tổng hóa đơn định kỳ đang chờ đến cuối tháng |
| `available_balance` | `Decimal` -> `int` | VNĐ | Không | `current_balance - pending_fixed_bills` |
| `days_observed` | `int` | ngày | Không | Số ngày trong cửa sổ quan sát |
| `active_spending_days` | `int` | ngày | Không | Số ngày có phát sinh chi biến đổi `> 0` |
| `daily_burn_rate` | `Decimal` -> `int` | VNĐ/ngày | Không | Tốc độ đốt tiền biến đổi được chọn |
| `fixed_costs_in_window` | `Decimal` -> `int` | VNĐ | Không | Tổng chi cố định đã tách riêng trong cửa sổ |
| `method_comparison` | `Mapping[str, int]` | VNĐ/ngày | Không | Đối chiếu `mean`, `ewm`, `huber` |
| `days_until_exhaustion` | `int` | ngày | **Có** | `floor(available_balance / daily_burn_rate)`; `null` khi thiếu dữ liệu / burn=0 / vượt 365 ngày |
| `predicted_exhaustion_date` | `date` -> ISO `str` | ngày | **Có** | `reference_date + days_until_exhaustion`; `null` theo bảng trạng thái |
| `remaining_days_in_month` | `int` | ngày | Không | Số ngày còn lại trong tháng (tính cả `reference_date`) |
| `recommended_daily_limit` | `Decimal` -> `int` | VNĐ/ngày | Không | Hạn mức chi biến đổi an toàn mỗi ngày tới cuối tháng |
| `is_burn_rate_critical` | `bool` | — | Không | `True` nếu `predicted_exhaustion_date` trước ngày cuối tháng |
| `daily_trend` | `tuple[dict, ...]` | VNĐ | Không | Chuỗi 14 ngày gần nhất (`date`, `daily_variable`, `ewm_7`) |
| `assumptions` | `tuple[str, ...]` | — | Không | Câu giả định tiếng Việt phục vụ giải thích |

- **Bảng ánh xạ trạng thái**:
  - `days_observed < 7` hoặc `active_spending_days < 3` -> `INSUFFICIENT_DATA` (`predicted_exhaustion_date = null`, vẫn tính `recommended_daily_limit`).
  - `available_balance <= 0` -> `NON_POSITIVE_BALANCE` (`predicted_exhaustion_date = reference_date`, `recommended_daily_limit = 0`).
  - `daily_burn_rate <= 0` -> `ZERO_BURN` (`predicted_exhaustion_date = null`, vẫn tính `recommended_daily_limit`).
  - `days_until_exhaustion > 365` -> `OK` + warning `"beyond_horizon"` (`predicted_exhaustion_date = null`).
- **Ví dụ JSON** (output chạy thật từ SV `24520001` trên `data/uit_student_expenses_dataset.csv` tại `reference_date = 2026-11-23`, `current_balance = 2.500.000đ`, `pending_fixed_bills = 0đ`, tách 3 danh mục có `RecurringBill`):

```json
{
  "status": "OK",
  "meta": {
    "engine": "burn_rate_forecaster",
    "version": "2.0.0",
    "method": "huber_daily_trend",
    "params": {
      "lookback_days": 30,
      "min_days_observed": 7,
      "min_active_days": 3,
      "huber_min_days": 14,
      "ewm_span": 7,
      "max_forecast_horizon_days": 365,
      "safety_buffer": 0,
      "n_fixed_categories": 3
    },
    "reference_date": "2026-11-23",
    "window_start": "2026-10-25",
    "window_end": "2026-11-23",
    "n_input_rows": 99,
    "warnings": []
  },
  "current_balance": 2500000,
  "pending_fixed_bills": 0,
  "available_balance": 2500000,
  "days_observed": 30,
  "active_spending_days": 29,
  "daily_burn_rate": 147870,
  "fixed_costs_in_window": 1575000,
  "method_comparison": {
    "mean_baseline": 283733,
    "ewm_baseline": 567892,
    "huber_daily_trend": 147870,
    "linear_daily_trend": 429630
  },
  "days_until_exhaustion": 16,
  "predicted_exhaustion_date": "2026-12-09",
  "remaining_days_in_month": 8,
  "recommended_daily_limit": 312500,
  "is_burn_rate_critical": false,
  "daily_trend": [
    {"date": "2026-11-19", "daily_variable": 137000, "ewm_7": 137437},
    {"date": "2026-11-20", "daily_variable": 0, "ewm_7": 103077},
    {"date": "2026-11-21", "daily_variable": 1334000, "ewm_7": 410808},
    {"date": "2026-11-22", "daily_variable": 1563000, "ewm_7": 698856},
    {"date": "2026-11-23", "daily_variable": 175000, "ewm_7": 567892}
  ],
  "assumptions": [
    "Chuỗi ngày tính theo múi giờ Việt Nam, đã tách 1,575,000đ chi cố định và trừ 0đ hóa đơn đang chờ vào số dư khả dụng.",
    "Phương pháp 'huber_daily_trend' đo tốc độ chi sinh hoạt điển hình trên 30 ngày quan sát (khoản mua lớn đột biến do bộ phát hiện bất thường cảnh báo riêng)."
  ]
}
```
*(Ghi chú: `daily_trend` thực tế trả đủ 14 ngày gần nhất `2026-11-10..2026-11-23`; bảng trên trích 5 ngày cuối để minh họa gọn).*

---

### 4.2. `SpendingAnomalyDetector` (triển khai ở Pha 3 — W4.03)

- **Lớp cha**: `BaseFinancialAnalyzer[AnomalyResult]` (`name = "spending_anomaly_detector"`, `version = "2.0.0"`).
- **Tham số constructor**:
  - `reference_date: date` (bắt buộc, keyword-only), `tz: tzinfo = VN_TZ`
  - `z_threshold: float = 3.5`, `iqr_k: float = 1.5`
  - `min_amount: Decimal = Decimal("100000")`, `min_group_size: int = 8`, `min_user_fallback_size: int = 20`, `median_multiple: float = 3.0`
- **Cột input**: `id`, `amount`, `transaction_date`; tùy chọn `category_id`, `category__name`, `is_fixed`, `note`.
- **Trường của `AnomalyResult(AnalysisResult)`**:

| Trường | Kiểu | Đơn vị | Cho phép `null` | Mô tả |
| :--- | :--- | :--- | :---: | :--- |
| `status`, `meta` | `AnalysisStatus`, `EngineMeta` | — | Không | `method="robust_z+iqr"`, ghi đủ ngưỡng trong `meta.params` |
| `total_analyzed` | `int` | giao dịch | Không | Tổng giao dịch chi biến đổi được xét (không gồm `is_fixed`) |
| `anomaly_count` | `int` | giao dịch | Không | Số giao dịch bị gắn cờ (theo đuôi trên) |
| `groups` | `tuple[GroupBaseline, ...]` | VNĐ | Không | Thống kê theo nhóm (`category`, `n`, `median`, `mad`, `q1`, `q3`, `upper_fence`, `comparison_group`) |
| `anomalies` | `tuple[AnomalyFinding, ...]` | VNĐ | Không | Danh sách bất thường (`id`, `amount`, `category`, `transaction_date`, `robust_z`, `upper_fence`, `comparison_group`, `reason`) |

- **Bảng trạng thái**:
  - Nhóm danh mục `< 8` mẫu và tổng giao dịch biến đổi `< 20` -> `INSUFFICIENT_DATA`, `anomaly_count = 0`.
  - Khi `MAD == 0` -> áp dụng luật dự phòng (`x > Q3 + 1.5*IQR` và `x >= 3 * median` và `x >= min_amount`), `status = OK` + warning `"mad_zero_fallback"`.
- **Ví dụ JSON** (output chạy thật từ SV `24520001` trên `data/uit_student_expenses_dataset.csv` tại `reference_date = 2026-11-23`, tổng 195 khoản `EXPENSE`, tách 39 giao dịch thuộc 3 danh mục cố định -> xét 156 khoản biến đổi):

```json
{
  "status": "OK",
  "meta": {
    "engine": "spending_anomaly_detector",
    "version": "2.0.0",
    "method": "robust_z+iqr",
    "params": {
      "z_threshold": 3.5,
      "iqr_k": 1.5,
      "min_amount": 100000,
      "min_group_size": 8,
      "min_user_fallback_size": 20,
      "median_multiple": 3.0,
      "modified_z_scale": 0.6745,
      "n_fixed_categories": 3
    },
    "reference_date": "2026-11-23",
    "window_start": "2026-09-25",
    "window_end": "2026-11-23",
    "n_input_rows": 156,
    "warnings": []
  },
  "total_analyzed": 156,
  "anomaly_count": 5,
  "groups": [
    {
      "category": "Giải trí & Trà sữa",
      "n": 32,
      "median": 49500,
      "mad": 12000,
      "q1": 40750,
      "q3": 81500,
      "upper_fence": 142625,
      "comparison_group": "category"
    },
    {
      "category": "Ăn uống Làng Đại học",
      "n": 63,
      "median": 39000,
      "mad": 9000,
      "q1": 28500,
      "q3": 47500,
      "upper_fence": 76000,
      "comparison_group": "category"
    }
  ],
  "anomalies": [
    {
      "id": "24520001-10",
      "amount": 1450000,
      "category": "Giải trí & Trà sữa",
      "transaction_date": "2026-11-22T19:35:00+07:00",
      "robust_z": 78.72,
      "anomaly_score": 78.72,
      "upper_fence": 142625,
      "comparison_group": "category",
      "reason": "Khoản 1,450,000đ gấp 29.3 lần trung vị danh mục 'Giải trí & Trà sữa' (49,500đ), vượt ngưỡng IQR 142,625đ (M=78.7 >= 3.5)."
    }
  ]
}
```
*(Ghi chú: Bảng `groups` thực tế trả đủ 6 danh mục và `anomalies` trả đủ 5 khoản bất thường của SV `24520001`; trên đây trích mẫu tiêu biểu).*

---

### 4.3. `FinancialHealthScorer` (triển khai ở Pha 3 — W4.03)

- **Lớp cha**: `BaseFinancialAnalyzer[HealthScoreResult]` (`name = "financial_health_scorer"`, `version = "2.0.0"`).
- **Tham số constructor**:
  - `reference_date: date` (bắt buộc, keyword-only), `tz: tzinfo = VN_TZ`
  - `monthly_budget_limit: Decimal | None`
  - `income_mtd: Decimal | None`
  - `days_until_exhaustion: int | None` (lấy từ `BurnRateResult` thông qua `AnalyticsService`)
  - `remaining_days_in_month: int`
  - `balance_status: AnalysisStatus`
- **Cột input**: `id`, `amount`, `transaction_date`; tùy chọn `category__is_essential`, `is_anomaly` (chỉ lọc tháng chứa `reference_date`).
- **Trường của `HealthScoreResult(AnalysisResult)`**:

| Trường | Kiểu | Đơn vị | Cho phép `null` | Mô tả |
| :--- | :--- | :--- | :---: | :--- |
| `status`, `meta` | `AnalysisStatus`, `EngineMeta` | — | Không | Ghi bộ trọng số chuẩn hóa trong `meta.params` |
| `financial_health_score` | `int` | điểm (0–100) | Không | Tổng điểm làm tròn nguyên từ các thành phần khả dụng |
| `risk_level` | `str` | — | Không | `SAFE` (>=75), `WARNING` (50–74), `HIGH_RISK_BROKE` (<50) |
| `components` | `tuple[HealthComponentScore, ...]` | điểm | Không | Breakdown từng thành phần (`name`, `raw_value`, `score`, `weight`, `weighted_contribution`) |
| `spending_structure` | `Mapping[str, Any]` | VNĐ / % | Không | Tổng chi tháng, thiết yếu vs không thiết yếu |
| `saving_recommendation` | `Mapping[str, Any]` | VNĐ/ngày | Không | Kết quả từ `SavingStrategy` tương ứng |

- **Bảng trạng thái**:
  - Thiếu dữ liệu cho một thành phần (vd chưa đặt ngân sách tháng) -> loại thành phần đó, chuẩn hóa lại trọng số còn lại về tổng `1.0`, ghi warning vào `meta.warnings`.
  - Chưa có giao dịch nào trong tháng của `reference_date` -> `INSUFFICIENT_DATA` (với `runway`/`budget_pace` tính trên phần khả dụng hoặc warning tương ứng).
- **Ví dụ JSON** (output chạy thật từ SV `24520001` tại `reference_date = 2026-11-23`, ngân sách tháng 4.500.000đ, thu nhập MTD 5.700.000đ, runway 16 ngày từ `BurnRateForecaster`):

```json
{
  "status": "OK",
  "meta": {
    "engine": "financial_health_scorer",
    "version": "2.0.0",
    "method": "weighted_health_score",
    "params": {
      "weights": {
        "budget_pace": 0.3,
        "runway": 0.3,
        "essential_mix": 0.2,
        "anomaly_rate": 0.1,
        "cashflow": 0.1
      },
      "safe_min_score": 75,
      "warning_min_score": 50
    },
    "reference_date": "2026-11-23",
    "window_start": "2026-11-01",
    "window_end": "2026-11-23",
    "n_input_rows": 78,
    "warnings": []
  },
  "financial_health_score": 45,
  "risk_level": "HIGH_RISK_BROKE",
  "components": [
    {
      "name": "budget_pace",
      "raw_value": 2.5197,
      "score": 0.0,
      "weight": 0.3,
      "weighted_contribution": 0.0,
      "description": "Tiến độ chi MTD 8,693,000đ so với mức phân bổ ngày 23/30 (pace=2.52)."
    },
    {
      "name": "runway",
      "raw_value": 2.0,
      "score": 100.0,
      "weight": 0.3,
      "weighted_contribution": 30.0,
      "description": "Ví dự kiến trụ được 16 ngày / 8 ngày còn lại trong tháng."
    },
    {
      "name": "essential_mix",
      "raw_value": 0.6114,
      "score": 22.15,
      "weight": 0.2,
      "weighted_contribution": 4.43,
      "description": "Tỷ trọng chi không thiết yếu tháng này đạt 61.1%."
    },
    {
      "name": "anomaly_rate",
      "raw_value": 0.0385,
      "score": 61.54,
      "weight": 0.1,
      "weighted_contribution": 6.15,
      "description": "Tỷ lệ giao dịch bất thường trong tháng là 3.8% (3/78 giao dịch)."
    },
    {
      "name": "cashflow",
      "raw_value": -0.5251,
      "score": 39.58,
      "weight": 0.1,
      "weighted_contribution": 3.96,
      "description": "Tỷ lệ giữ lại dòng tiền tháng này đạt -52.5% (thu 5,700,000đ vs chi 8,693,000đ)."
    }
  ],
  "spending_structure": {
    "total_spent": 8693000,
    "essential_spent": 3378000,
    "non_essential_spent": 5315000,
    "essential_percentage": 38.86,
    "non_essential_percentage": 61.14
  },
  "saving_recommendation": {
    "strategy_mode": "EMERGENCY_SURVIVAL",
    "title": "Chế độ Tiết kiệm Khẩn cấp Cuối tháng (Siết chi không thiết yếu)",
    "recommended_daily_cap": 234375
  }
}
```

---

### 4.4. `SpendingStructure` & `ReportExporters` (triển khai ở Pha 4 — W4.04)

1. **`AnalyticsService.spending_structure(...)` (`apps/finance/services/analytics_service.py`)**:
   - **Phương pháp**: `pandas_groupby_pivot` (thuần Pandas `groupby` + `pd.pivot_table`, **không gọi `ModelRegistry`/`MLModelRegistry`**).
   - **Cửa sổ mặc định**: 30 ngày gần nhất (`[end - 29 days, end]`), tối đa 366 ngày.
   - **Đầu ra JSON** (output chạy thật từ SV `24520001`, `seed=221`, `reference_date = 2026-11-23`):
     - `status`: `"OK"` (hoặc `"INSUFFICIENT_DATA"` nếu cửa sổ không có giao dịch)
     - `meta`: `EngineMeta(engine="spending_structure", version="2.0.0", method="pandas_groupby_pivot", n_input_rows=99, window_start="2026-10-25", window_end="2026-11-23")`
     - `summary`: `{"total_spent": 8956000, "essential_spent": 5643000, "non_essential_spent": 3313000, "essential_percentage": 63.0, "non_essential_percentage": 37.0, "transaction_count": 99}`
     - `by_category`: mảng các nhóm sắp giảm dần theo `amount` (`category`, `is_essential`, `transaction_count`, `amount`, `percentage`)
     - `by_week`: mảng pivot theo Thứ Hai đầu tuần ISO (`week_start`, `essential`, `non_essential`, `total`)

2. **`CSVReportExporter` & `ExcelReportExporter` (`apps/finance/engines/exporters.py`)**:
   - Kế thừa `BaseReportExporter(ABC)` (Strategy Pattern, 100% Python thuần).
   - Chống CSV/Excel formula injection bằng `sanitize_spreadsheet_cell()` (chèn `'` trước `= + - @ \t \r`).
   - `CSVReportExporter`: mã hóa `utf-8-sig` (UTF-8 BOM cho Excel Windows).
   - `ExcelReportExporter`: xuất 2 sheet chuẩn `GiaoDich` (bảng chi tiết) và `TongHop` (chỉ số tổng hợp, burn-rate, health score, `engine_version`).
   - Header `Content-Disposition` (từ `AnalyticsService.build_export`): `attachment; filename="bao-cao-chi-tieu_<student_code>_<start>_<end>.<ext>"; filename*=UTF-8''...` (chuẩn RFC 6266 / 5987).

---

## 5. Quy tắc đánh phiên bản (`MAJOR.MINOR.PATCH`)

Mỗi `EngineMeta.version` tuân theo Semantic Versioning và được gắn vào cả output API lẫn message cảnh báo lưu DB:

| Mức tăng | Khi nào tăng | Ví dụ |
| :--- | :--- | :--- |
| **MAJOR** (`2.0.0` -> `3.0.0`) | Thay đổi phương pháp lõi hoặc thêm/bớt/đổi tên trường trong dataclass kết quả (phá vỡ schema). | Đổi từ Robust Z-Score sang mô hình đa biến khác, hoặc đổi tên trường JSON output. |
| **MINOR** (`2.0.0` -> `2.1.0`) | Thay đổi giá trị ngưỡng mặc định hoặc bổ sung mã warning mới mà vẫn giữ nguyên cấu trúc trường output. | Đổi `min_amount` từ `100.000đ` lên `150.000đ`, hoặc đổi `lookback_days` mặc định. |
| **PATCH** (`2.0.0` -> `2.0.1`) | Sửa lỗi cài đặt, tối ưu hiệu năng vector hóa hoặc sửa câu chữ `assumptions`/`reason` không làm đổi giá trị số. | Sửa lỗi định dạng chuỗi VNĐ trong `reason`. |
