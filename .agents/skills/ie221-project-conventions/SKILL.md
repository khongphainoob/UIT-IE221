---
name: ie221-project-conventions
description: Quy chuẩn kiến trúc, Coding Conventions, phân rã 5 Module (22 chức năng - 30 RESTful APIs), 3 bài toán ML Serving và quy tắc chống trừ điểm báo cáo cho Đồ án IE221 (Kỹ thuật lập trình Python - UIT). Đọc skill này trước khi thêm/sửa bất kỳ tính năng hay tài liệu nào trong dự án.
---

# IE221 Project Architecture & Coding Conventions Skill

## 1. Mục tiêu của Skill
Đảm bảo mọi đoạn code, sơ đồ StarUML, kịch bản kiểm thử `pytest` và tài liệu báo cáo của đồ án **XÂY DỰNG HỆ THỐNG BACKEND RESTFUL API QUẢN LÝ VÀ PHÂN TÍCH DỰ BÁO CHI TIÊU SINH VIÊN** luôn thống nhất 100%, không dư thừa code, không sai lệch tên lớp/phương thức và đạt mốc điểm **9.5 – 10.0**.

---

## 2. Quy tắc Kiến trúc 5 Tầng (Hybrid MVT + Service-Repository + ML Engine)

```text
HTTP Request -> urls.py -> View (APIView/TemplateView)
                             ├── Serializer (Validate Input / Format JSON Output)
                             └── Service (@transaction.atomic)
                                   ├── Repository (ORM: select_related, select_for_update, aggregate)
                                   │     └── Model (7 bảng chuẩn 3NF kế thừa BaseModel)
                                   └── Engine (BaseFinancialAnalyzer ABC, Python thuần — không Deep Learning; model .joblib nhận qua ModelProvider)
```

### Quy tắc Cấm (Anti-Patterns):
1. **CẤM** gọi `Model.objects...` trực tiếp bên trong `views/` (trừ các view quản trị đơn giản hoặc phải đi qua `Repository`/`Service`).
2. **CẤM** cộng/trừ `wallet.balance` mà không có `@transaction.atomic` và `select_for_update()`.
3. **CẤM** dùng kiểu `float` khi cộng/trừ tiền trong `services/` (phải dùng `Decimal`).
4. **CẤM** tạo thêm bảng CSDL vượt quá **7 bảng chuẩn 3NF** đã thiết kế:
   - `UserAccount`, `Wallet`, `ExpenseCategory`, `MonthlyBudget`, `ExpenseTransaction`, `RecurringBill`, `BudgetAlertLog`.

---

## 3. Ánh xạ 1:1 giữa Code OOP và StarUML / Draw.io Class Diagram

| Tính chất OOP / Pattern | Lớp / Giao diện trong Code | Phương thức / Thuộc tính bắt buộc |
| :--- | :--- | :--- |
| **Abstraction + Template Method** | `BaseFinancialAnalyzer(ABC, Generic[TResult])` (`engines/base_analyzer.py`) | `@final analyze()`, `export_report()`, `@abstractmethod preprocess()`, `@abstractmethod has_enough_data()`, `@abstractmethod insufficient_result()`, `@abstractmethod compute()` |
| **Immutable Data Contract** | `AnalysisResult`, `EngineMeta`, `BurnRateResult`, `AnomalyResult`, `HealthScoreResult` (`engines/contracts.py`) | `@dataclass(frozen=True, slots=True)`, `MappingProxyType`, `AnalysisStatus(str, Enum)`, `RiskLevel(str, Enum)`, `to_dict()` |
| **Inheritance (Models)** | `BaseModel` / `TimeStampedSoftDeleteModel` (`core/models.py`) | `id` (UUIDv4), `created_at`, `updated_at`, `is_deleted`, `soft_delete()`, `restore()` |
| **Inheritance (Engines)** | `BurnRateForecaster`, `SpendingAnomalyDetector`, `FinancialHealthScorer` | Kế thừa `BaseFinancialAnalyzer<TResult>`, 100% Python thuần (không import Django/DRF) |
| **Polymorphism (Strategy 1)** | `SavingStrategy(ABC)` (`engines/risk_classifier.py`) | `BalancedEarlyMonthStrategy`, `EmergencyEndOfMonthStrategy` ghi đè `build_recommendation()` |
| **Polymorphism (Strategy 2)** | `BaseReportExporter(ABC)` (`engines/exporters.py`) | `CSVReportExporter`, `ExcelReportExporter` ghi đè `generate()`, dùng `sanitize_spreadsheet_cell()` chống CSV/Excel injection |
| **Encapsulation** | Thuộc tính cấu hình read-only có tiền tố `_` | `_reference_date`, `_tz`, `_current_balance`, `_z_threshold` + `@property` (Engine thiết kế stateless) |
| **Template Method** | `BaseFinancialAnalyzer.analyze()` (`engines/base_analyzer.py`) | Cố định `validate → preprocess → has_enough_data → insufficient_result/compute`; 3 engine chỉ ghi đè từng bước |

---

## 4. Ba Bài toán Phân tích & Dự báo (`apps/finance/engines/`)

1. **Burn-Rate Forecaster (`burn_rate_engine.py` — `BurnRateForecaster`)**:
   - **Tiền xử lý (`preprocessing.py`)**: Chuyển giờ địa phương `Asia/Ho_Chi_Minh` (`tz_convert` trước `normalize`), tách khoản chi cố định (`is_fixed` từ `RecurringBill`) khỏi chi biến đổi, `resample('D').sum()` và `reindex(..., fill_value=0)` tới `reference_date`.
   - **Mô hình**: Fit trực tiếp `HuberRegressor` trên chuỗi **chi biến đổi theo ngày** của chính sinh viên (mặc định khi `days_observed >= 14`), đối chiếu cùng `mean_baseline`, `ewm_baseline` (`span=7`), `linear_daily_trend` và được chọn bằng backtest 23/7 ngày (`scripts/evaluate_burn_rate.py`).
   - **Đầu ra (`BurnRateResult`)**: `status`, `meta`, `available_balance` (đã trừ hóa đơn định kỳ đang chờ), `daily_burn_rate`, `fixed_costs_in_window`, `method_comparison`, `days_until_exhaustion`, `predicted_exhaustion_date`, `recommended_daily_limit`, `assumptions`.
2. **Spending Anomaly Detector (`anomaly_engine.py` — `SpendingAnomalyDetector`)**:
   - **Phương pháp**: Thống kê kháng nhiễu theo nhóm danh mục (`>= 8` mẫu, fallback toàn user `>= 20` mẫu), vector hóa bằng `groupby().transform(...)`. Gắn cờ chỉ ở đuôi trên khi thỏa đồng thời **Modified Z-Score** (`M = 0.6745·(x − median)/MAD >= 3.5`), **hàng rào IQR** (`x > Q3 + 1.5·IQR`) và **sàn số tiền** (`x >= 100.000đ`), có luật dự phòng khi `MAD == 0` (`mad_zero_fallback`). Bỏ qua khoản cố định `is_fixed`.
   - **Đầu ra (`AnomalyResult` & `evaluate_candidate`)**: Trả từng `AnomalyFinding` kèm `reason` tiếng Việt giải thích trung vị/ngưỡng/nhóm so sánh; hỗ trợ cả đường real-time trong `TransactionService` (không tự rò rỉ dữ liệu) và quét hàng loạt idempotent trong `AnalyticsService.scan_anomalies()`.
3. **Financial Health Score & SavingStrategy (`health_score.py` — `FinancialHealthScorer`)**:
   - **Phương pháp**: Chấm điểm minh bạch thang 0–100 trên **riêng tháng của `reference_date`** gồm 5 thành phần (`budget_pace 30%`, `runway 30%`, `essential_mix 20%`, `anomaly_rate 10%`, `cashflow 10%`), tự chuẩn hóa lại trọng số khi thiếu dữ liệu (vd chưa đặt ngân sách tháng). Nhận `days_until_exhaustion` từ `BurnRateForecaster` qua `AnalyticsService` (không lồng engine).
   - **Đầu ra (`HealthScoreResult`)**: `financial_health_score`, `risk_level` (`SAFE >= 75` / `WARNING 50–74` / `HIGH_RISK_BROKE < 50`), bảng `components` breakdown và khuyến nghị từ `SavingStrategy`.
   *(Lưu ý phạm vi v2.0 — quyết định D1–D3: Đã gỡ `burn_rate_huber.joblib` viết tay, `IsolationForest` 1 chiều, `RiskClassifier` RF/MLP (Deep Learning) và `MLModelRegistry`; **không** thêm lại mô hình huấn luyện sẵn nếu chưa có dữ liệu nhãn thật + script huấn luyện + số đo đánh giá. Mọi bài toán phân tích đều có số liệu đánh giá định lượng thật).*
4. **ML Risk Classifier (`ml_risk.py` — `MLRiskClassifier`, v2.1, tham khảo)**:
   - **Phương pháp**: `RandomForestClassifier` train offline trên Berka PKDD'99 (`scripts/research/train_risk_berka.py`), 9 đặc trưng tỷ lệ từ `risk_features.compute_risk_features()` (dùng chung train & serving), model nạp qua Singleton `MLModelRegistry` và truyền vào engine bằng Protocol `ModelProvider`.
   - **Đầu ra (`MLRiskResult`)**: `risk_probability`, `risk_level` theo ngưỡng out-of-fold, `risk_factors`, `model_info`, `disclaimer`. Thiếu artifact → `ModelUnavailableException` (503). Số liệu: `docs/ml_risk_berka_model_card.md`.

---

## 5. Quy tắc Chống Trừ Điểm Báo cáo Word & Slide Bảo vệ
- **Trang bìa**: Tuyệt đối **KHÔNG** ghi tên Giảng viên hướng dẫn (GVHD) trên cả Báo cáo Word và Slide.
- **Mục 1 (Giới thiệu)**: Đúng **10 dòng, chia 2 đoạn văn** (Đoạn 1: Làm gì - Công cụ - Kết quả; Đoạn 2: Cam kết minh bạch học thuật).
- **Nội dung chính (Mục 1 -> Mục 5)**: Từ **5 đến tối đa 10 trang** (không có lời cảm ơn, tóm tắt, mục lục).
- **Cấm chèn Code / Ảnh chụp màn hình vào phần ruột (Mục 1–5)**: Toàn bộ ảnh chụp Swagger/Postman/Pytest và đoạn code phải đẩy xuống **4 Phụ lục bắt buộc** (Phụ lục Phân công nhiệm vụ, Phụ lục Tóm tắt kết quả, Phụ lục Hình, Phụ lục Code).
- **Demo trên lớp (8 phút trình bày + 8 phút vấn đáp)**: Chuyển VS Code sang **Light Mode (Nền sáng)** trước khi lên bảng.

---

## 6. Liên kết Quy trình Phát triển Tính năng, Git Workflow, Testing & Đóng Task
Khi bắt đầu code một tính năng mới, sửa lỗi, chạy kiểm thử hoặc tạo Commit/Pull Request, hãy đọc thêm Skill:
- [`ie221-feature-workflow-git-testing`](../ie221-feature-workflow-git-testing/SKILL.md)
- Mẫu Pull Request: [`.github/PULL_REQUEST_TEMPLATE.md`](../../../.github/PULL_REQUEST_TEMPLATE.md)
- Mẫu Issue/Task: [`.github/ISSUE_TEMPLATE/feature_task.md`](../../../.github/ISSUE_TEMPLATE/feature_task.md)

