# Đặc Tả Cập Nhật Class Diagram (Trang 03 — Module 5 Analytics Engine)

> **Mục đích**: Mô tả chính xác 1:1 các lớp, thuộc tính, phương thức và quan hệ UML 2.5 cần cập nhật trên **Trang 03 (`03 - Module Ăn Điểm OOP & Design Patterns`)** của file [`UIT-IE221_Class_Diagram_Final.drawio`](../UIT-IE221_Class_Diagram_Final.drawio) sau khi hoàn thành Pha 1–4 (W4.01–W4.04).
> **Lý do tạo file này**: Môi trường phát triển hiện không cài CLI `draw.io` để tự động xuất lại PNG/PDF từ `.drawio`. Tài liệu này giúp thành viên nhóm mở Draw.io cập nhật đúng 100% theo code thật và xuất lại `docs/diagrams/class_03_oop_design_patterns.png` + `UIT-IE221_Class_Diagram_Final.pdf` trong 5 phút.

---

## 1. Tóm tắt các thay đổi so với bản Trang 03 cũ

| Thành phần cũ trên sơ đồ | Thay đổi ở bản mới (W4.04) | Lý do (Quyết định §10) |
| :--- | :--- | :--- |
| `BaseFinancialAnalyzer` (stateful: `_raw_data`, `_is_preprocessed`, `run_inference()`, `execute_analysis()`) | Đổi thành **`BaseFinancialAnalyzer<TResult>`** (stateless, Generic + Template Method `@final analyze(records): TResult`, `export_report(result): dict`, `#preprocess()`, `#has_enough_data()`, `#insufficient_result()`, `#compute()`) | Chống gọi sai thứ tự, ép mọi engine đều đi qua validate & kiểm tra thiếu dữ liệu (G6, CS01). |
| `BurnRateAnalyzer` | Đổi tên thành **`BurnRateForecaster`** (fit `HuberRegressor` trên chuỗi ngày của user, bỏ mũi tên tới `MLModelRegistry`) | D1 & D4 — bỏ artifact viết tay, 1 khái niệm = 1 tên. |
| `AnomalyDetectionEngine` | Đổi tên thành **`SpendingAnomalyDetector`** (Modified Z-Score + IQR theo danh mục, thêm `evaluate_candidate()`, bỏ mũi tên tới `MLModelRegistry`) | D4 & CS07–CS10 — bỏ `IsolationForest` 1 chiều. |
| `RiskClassifier` (RF + MLP) | Thay bằng **`FinancialHealthScorer`** (5 thành phần theo tháng, bỏ mũi tên tới `MLModelRegistry`, giữ mũi tên phụ thuộc tới `SavingStrategy`) | D2 & D4 — minh bạch, tính tay được 100%, không dùng model thiếu script train. |
| Không có cụm Data Contract | Thêm cụm bất biến: **`AnalysisResult`** `◆──>` **`EngineMeta`**, và 3 lớp con `BurnRateResult`, `AnomalyResult`, `HealthScoreResult` kế thừa **`──▷`** `AnalysisResult` | Khóa kết quả bất biến (`frozen=True, slots=True`), chuẩn hóa `status` & `meta.version`. |
| `AnalyticsAPIViews` gọi thẳng Engine & Exporter | Chèn **`AnalyticsService`** vào giữa: `AnalyticsAPIViews` `- - ->` `AnalyticsService`; `AnalyticsService` `◇──>` 3 Repository (`TransactionRepository`, `WalletRepository`, `BudgetRepository`) và `- - ->` 3 Engine + `BaseReportExporter` | Tách biệt View (HTTP) khỏi Business Logic & ORM (`0` gọi `Model.objects` ở View). |
| `MLModelRegistry` nối trực tiếp với 3 Engine | Bỏ 3 mũi tên tới 3 engine thống kê. **v2.1**: giữ `MLModelRegistry` (Singleton) + Protocol `ModelProvider`, chỉ nối tới engine mới **`MLRiskClassifier`** (RandomForest train trên Berka) | D3: chỉ giữ registry khi có artifact thật kèm script train và số đo kiểm chứng (Pha 6 đạt ROC-AUC 0,807). |
| Không có | Thêm **`MLRiskClassifier`** `──▷` `BaseFinancialAnalyzer`, `..>` `MLRiskResult` (`──▷` `AnalysisResult`), `..>` `ModelProvider`; `MLModelRegistry` `..▷` `ModelProvider` (realization) | Tín hiệu ML tham khảo đặt cạnh Health Score (`GET analytics/ml-risk/`). |

---

## 2. Sơ đồ Class Diagram chuẩn mới (Mermaid — khớp 1:1 với code)

```mermaid
classDiagram
    direction TB

    class AnalyticsAPIViews {
        <<Presentation / Thin View>>
        +BurnRateForecastAPIView.get()
        +AnomalyDetectionAPIView.get()
        +AnomalyScanAPIView.post()
        +FinancialHealthScoreAPIView.get()
        +SpendingStructureAPIView.get()
        +ReportExportAPIView.get()
    }

    class AnalyticsService {
        <<Service / Orchestrator>>
        +transaction_repo: TransactionRepository
        +wallet_repo: WalletRepository
        +budget_repo: BudgetRepository
        +forecast_burn_rate(user_id, reference_date, lookback_days) BurnRateResult
        +detect_anomalies(user_id, start_date, end_date) AnomalyResult
        +scan_anomalies(user_id, start_date, end_date) tuple
        +financial_health(user_id, month, year) HealthScoreResult
        +spending_structure(user_id, start_date, end_date) dict
        +build_export(user_id, student_code, export_format) ExportReportPayload
    }

    class TransactionRepository {
        +get_expense_history(*, user_id, start, end, tz) list
        +get_monthly_income_sum(*, user_id, month, year) Decimal
        +bulk_update_anomaly_flags(*, user_id, score_by_tx_id) int
    }

    class WalletRepository {
        +get_total_balance(*, user_id) Decimal
    }

    class BudgetRepository {
        +get_fixed_category_ids(*, user_id) frozenset
        +get_pending_fixed_bills_total(*, user_id, reference_date) Decimal
        +get_month_budget_limit(*, user_id, month, year) Decimal
        +create_anomaly_alert_if_absent(*, user_id, transaction_id, message) tuple
    }

    class BaseFinancialAnalyzer~TResult~ {
        <<abstract / Template Method>>
        +name: ClassVar~str~
        +version: ClassVar~str~
        -_reference_date: date
        -_tz: tzinfo
        +analyze(records) TResult
        +export_report(result) dict
        #preprocess(df)* DataFrame
        #has_enough_data(df)* bool
        #insufficient_result(df)* TResult
        #compute(df)* TResult
    }

    class BurnRateForecaster {
        -_current_balance: Decimal
        -_pending_fixed_bills: Decimal
        -_fixed_category_ids: frozenset
        -_lookback_days: int
        #preprocess(df) DataFrame
        #has_enough_data(df) bool
        #insufficient_result(df) BurnRateResult
        #compute(df) BurnRateResult
    }

    class SpendingAnomalyDetector {
        -_z_threshold: float
        -_iqr_k: float
        -_min_amount: Decimal
        -_min_group_size: int
        +evaluate_candidate(history, candidate) AnomalyCandidateEvaluation
        #preprocess(df) DataFrame
        #has_enough_data(df) bool
        #insufficient_result(df) AnomalyResult
        #compute(df) AnomalyResult
    }

    class FinancialHealthScorer {
        -_monthly_budget_limit: Decimal
        -_income_mtd: Decimal
        -_days_until_exhaustion: int
        #preprocess(df) DataFrame
        #has_enough_data(df) bool
        #insufficient_result(df) HealthScoreResult
        #compute(df) HealthScoreResult
    }

    class EngineMeta {
        <<frozen dataclass>>
        +engine: str
        +version: str
        +method: str
        +params: MappingProxyType
        +reference_date: date
        +window_start: date
        +window_end: date
        +n_input_rows: int
        +warnings: tuple
    }

    class AnalysisResult {
        <<frozen dataclass>>
        +status: AnalysisStatus
        +meta: EngineMeta
        +to_dict() dict
    }

    class BurnRateResult {
        <<frozen dataclass>>
        +daily_burn_rate: Decimal
        +available_balance: Decimal
        +days_until_exhaustion: int
        +predicted_exhaustion_date: date
    }

    class AnomalyResult {
        <<frozen dataclass>>
        +total_analyzed: int
        +anomaly_count: int
        +groups: tuple
        +anomalies: tuple
    }

    class HealthScoreResult {
        <<frozen dataclass>>
        +financial_health_score: int
        +risk_level: RiskLevel
        +components: tuple
        +saving_recommendation: Mapping
    }

    class SavingStrategy {
        <<abstract / Strategy>>
        +build_recommendation(daily_limit, non_essential_pct)* dict
    }

    class BalancedEarlyMonthStrategy {
        +build_recommendation(daily_limit, non_essential_pct) dict
    }

    class EmergencyEndOfMonthStrategy {
        +build_recommendation(daily_limit, non_essential_pct) dict
    }

    class BaseReportExporter {
        <<abstract / Strategy>>
        +content_type: str
        +file_extension: str
        +generate()* bytes
    }

    class CSVReportExporter {
        +generate() bytes
    }

    class ExcelReportExporter {
        +generate() bytes
    }

    class MLRiskClassifier {
        #ModelProvider _model_provider
        #int _window_days
        #float _current_balance
        +preprocess(df) DataFrame
        +has_enough_data(df) bool
        +compute(df) MLRiskResult
    }

    class MLRiskResult {
        +risk_probability: float
        +risk_level: RiskLevel
        +risk_factors: tuple
        +disclaimer: str
    }

    class ModelProvider {
        <<Protocol>>
        +get_model(name) Any
    }

    class ModelRegistry {
        +artifact_dir: Path
        +get_model(name) Any
    }

    class MLModelRegistry {
        <<Singleton>>
        +get_instance()$ MLModelRegistry
        +reset_instance()$
    }

    AnalyticsAPIViews ..> AnalyticsService : calls
    AnalyticsService o--> TransactionRepository
    AnalyticsService o--> WalletRepository
    AnalyticsService o--> BudgetRepository
    AnalyticsService ..> BurnRateForecaster : orchestrates
    AnalyticsService ..> SpendingAnomalyDetector : orchestrates
    AnalyticsService ..> FinancialHealthScorer : orchestrates
    AnalyticsService ..> MLRiskClassifier : orchestrates
    AnalyticsService ..> MLModelRegistry : get_instance()
    AnalyticsService ..> BaseReportExporter : build_export()

    BaseFinancialAnalyzer <|-- BurnRateForecaster
    BaseFinancialAnalyzer <|-- SpendingAnomalyDetector
    BaseFinancialAnalyzer <|-- FinancialHealthScorer
    BaseFinancialAnalyzer <|-- MLRiskClassifier
    MLRiskClassifier ..> ModelProvider : depends on
    ModelRegistry ..|> ModelProvider : realizes
    ModelRegistry <|-- MLModelRegistry

    AnalysisResult *-- EngineMeta : composition
    AnalysisResult <|-- BurnRateResult
    AnalysisResult <|-- AnomalyResult
    AnalysisResult <|-- HealthScoreResult
    AnalysisResult <|-- MLRiskResult

    BurnRateForecaster ..> BurnRateResult : produces
    SpendingAnomalyDetector ..> AnomalyResult : produces
    FinancialHealthScorer ..> HealthScoreResult : produces
    MLRiskClassifier ..> MLRiskResult : produces

    FinancialHealthScorer ..> SavingStrategy : selects by risk_level
    SavingStrategy <|-- BalancedEarlyMonthStrategy
    SavingStrategy <|-- EmergencyEndOfMonthStrategy

    BaseReportExporter <|-- CSVReportExporter
    BaseReportExporter <|-- ExcelReportExporter
```

---

## 3. Checklist thao tác khi vẽ lại trên Draw.io

1. Mở [`UIT-IE221_Class_Diagram_Final.drawio`](../UIT-IE221_Class_Diagram_Final.drawio) bằng `app.diagrams.net`, chọn tab **`03 - Module Ăn Điểm OOP & Design Patterns`**.
2. Đổi tên và phương thức của 4 hộp Engine chính đúng theo bảng §1 và sơ đồ §2 (lưu ý in nghiêng 4 phương thức `@abstractmethod`: `preprocess`, `has_enough_data`, `insufficient_result`, `compute`).
3. Thêm hộp `AnalyticsService` nối từ `AnalyticsAPIViews` xuống 3 Engine, 3 Repository và `BaseReportExporter`.
4. Thêm hộp `AnalysisResult` + `EngineMeta` (mũi tên Composition `◆──>`) và 3 lớp con Result (`──▷`).
5. Xóa 3 đường nét đứt từ `MLModelRegistry` vào 3 Engine thống kê; thêm hộp `MLRiskClassifier` (kế thừa `BaseFinancialAnalyzer`), `MLRiskResult`, Protocol `ModelProvider` và nối `MLModelRegistry` (Singleton) `..▷` `ModelProvider` (v2.1).
6. Xuất lại:
   - `File → Export as → PNG...` (Zoom `200%`) → ghi đè `docs/diagrams/class_03_oop_design_patterns.png`.
   - `File → Export as → PDF...` (All Pages) → ghi đè `docs/diagrams/UIT-IE221_Class_Diagram_Final.pdf`.
