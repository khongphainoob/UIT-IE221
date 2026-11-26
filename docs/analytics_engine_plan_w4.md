# Kế Hoạch Module 5 — Analytics Engine (W4.01 → W4.04)

> **Phạm vi**: W4.01 Khung `BaseFinancialAnalyzer` · W4.02 Burn-Rate Forecaster · W4.03 Anomaly Detector & Financial Health Score · W4.04 Analytics REST API.
> **Phụ thuộc**: W3.05 (tầng Service/Repository), W2.01 (seed data `2452xxxx`, `data/uit_student_expenses_dataset.csv`).
> **Nguyên tắc xuyên suốt**: engine là **Python thuần** (Pandas/NumPy), **không biết HTTP, không biết Django**; mọi con số trả về phải **giải thích được** (input → phương pháp → ngưỡng → giới hạn) và **tái lập được** (cùng input + cùng `reference_date` → cùng output).

---

## 0. Cách đọc tài liệu này

| Phần | Nội dung | Dùng khi |
| :--- | :--- | :--- |
| §1 | Hiện trạng code & các lỗ hổng đã kiểm chứng (có bằng chứng) | Hiểu vì sao phải làm lại một phần |
| §2 | Chiến lược kỹ thuật Python + bảng framework (dùng gì, để làm gì, làm thế nào) | Viết báo cáo mục "Công nghệ", trả lời vấn đáp |
| §3 | Kiến trúc đích & cây thư mục | Trước khi code |
| §4 → §7 | Kế hoạch chi tiết từng task W4.01 → W4.04 (thiết kế, file, test, DoD) | Khi code từng task |
| §8 | **15 case study** — vấn đề thật → phân tích → giải pháp → test chứng minh | Demo, vấn đáp, phụ lục báo cáo |
| §9 | Thứ tự thực hiện, nhánh Git, rủi ro | Lập lịch |
| §10 | Các quyết định cần nhóm chốt | Họp nhóm |
| §11 | Đặc tả file giải thích cuối cùng (`analytics_engine_explained.md`) | Khi hoàn thành |

---

## 1. Hiện Trạng & Gap Analysis (đã kiểm chứng ngày 23/11/2026)

Test hiện tại: `pytest` **28 passed**. Code engine đã có khung, nhưng chưa đạt tiêu chí nghiệm thu của W4.01–W4.04. Các lỗi dưới đây được kiểm chứng bằng cách đọc code, nạp artifact `.joblib` và phân tích dataset seed.

| # | Vấn đề | Bằng chứng | Vi phạm tiêu chí |
| :-: | :--- | :--- | :--- |
| G1 | "Pre-trained `HuberRegressor`" thực chất là trọng số cố định: `coef_ = [0.45, 0.55]`, `intercept_ = 0` → `predict([a, r]) = 0.45·a + 0.55·r`. Không có script train (`scripts/train_offline_artifacts.py` được nhắc ở [model_registry.py:58](../apps/finance/engines/model_registry.py#L58) nhưng **không tồn tại**). | Nạp `artifacts/burn_rate_huber.joblib` | "Không áp dụng pattern/mô hình hình thức mà không giải thích được" |
| G2 | `IsolationForest` 1 chiều (`n_features_in_=1`, `contamination=0.05`) gắn cờ `-1` cho **5.000đ** và 150.000đ; code phải AND thêm điều kiện IQR để che ([anomaly_engine.py:80-82](../apps/finance/engines/anomaly_engine.py#L80-L82)) → IF không đóng góp thông tin ngoài IQR. | `predict([[5000]]) = -1` | "Chỉ dùng IsolationForest nếu dữ liệu đủ và có cách giải thích" |
| G3 | Health Score so **tổng chi toàn bộ lịch sử** với **hạn mức 1 tháng** ([risk_classifier.py:122](../apps/finance/engines/risk_classifier.py#L122), [:141](../apps/finance/engines/risk_classifier.py#L141)). SV `24520001` có 17.688.000đ chi trong 60 ngày / 4.500.000đ → `budget_usage_ratio ≈ 3,93` → luôn bị trừ tối đa 45 điểm. | Phân tích CSV seed | "Kết quả có ý nghĩa" |
| G4 | Chia ngày theo **UTC** (`utc=True` rồi `tz_localize(None)`, [burn_rate_engine.py:62-64](../apps/finance/engines/burn_rate_engine.py#L62-L64)) trong khi `TIME_ZONE = "Asia/Ho_Chi_Minh"` → giao dịch 0h–7h sáng giờ VN bị dồn sang ngày hôm trước. | `config/settings.py:145` | Chuẩn hóa theo ngày sai |
| G5 | `resample('D')` chỉ chạy từ giao dịch đầu đến **giao dịch cuối**, không kéo tới `reference_date` → những ngày gần nhất không chi tiêu bị bỏ qua, burn rate bị thổi phồng. | [burn_rate_engine.py:66-71](../apps/finance/engines/burn_rate_engine.py#L66-L71) | "Xử lý ngày không phát sinh giao dịch" |
| G6 | Không có ngưỡng dữ liệu tối thiểu cho burn-rate: chỉ 1 giao dịch vẫn trả `predicted_exhaustion_date`. | [burn_rate_engine.py:105-142](../apps/finance/engines/burn_rate_engine.py#L105-L142) | "Không trả ngày dự báo vô lý khi thiếu dữ liệu" |
| G7 | Tiền phòng KTX 450.000đ (khoản cố định, `FIXED_KTX_BILL`) được tính chung vào burn rate biến đổi. | Seed: 2 khoản/SV ở `day_offset` 3 và 32 | "Loại trừ/giải thích khoản cố định" |
| G8 | Z-Score dùng mean/std **toàn bộ danh mục gộp chung** → trà sữa 1,45 triệu bị so với cơm 39.000đ; và với n nhỏ, z lớn nhất có thể đạt là `√(n−1)` (vì `np.std` dùng `ddof=0`; n=3 → 1,41; n=7 → 2,45) nên với mọi nhóm n ≤ 7, ngưỡng 2,5 **không bao giờ** kích hoạt. | [anomaly_engine.py:51-68](../apps/finance/engines/anomaly_engine.py#L51-L68) | "Feature/nhóm so sánh phù hợp", "tránh gắn cờ khi ít mẫu" |
| G9 | View gọi ORM trực tiếp `ExpenseTransaction.objects.filter(...).update(...)` ([analytics_views.py:101](../apps/finance/views/analytics_views.py#L101)); chưa có `AnalyticsService`; `web_views.py` cũng tự khởi tạo engine. | Vi phạm quy tắc cấm số 1 trong `ie221-project-conventions` | "Tách preprocessing/validation/inference khỏi View" |
| G10 | Engine import Django gián tiếp (`model_registry.py` → `django.conf.settings`, [model_registry.py:10](../apps/finance/engines/model_registry.py#L10)) → không unit test engine thuần được. | | "Engine độc lập với HTTP layer" |
| G11 | Quét anomaly bằng `POST` 2 lần → sinh 2 `BudgetAlertLog` trùng; không gắn `transaction_id` cho alert. | [analytics_views.py:100-112](../apps/finance/views/analytics_views.py#L100-L112) | "Log cảnh báo theo quy tắc đã duyệt" |
| G12 | API không nhận `start_date`/`end_date`/`month`; repository có hỗ trợ nhưng view không truyền. Tên file export cố định, không có khoảng thời gian; ghi chú bắt đầu bằng `=` có thể thành công thức trong Excel (CSV injection). | [analytics_views.py:222](../apps/finance/views/analytics_views.py#L222), [exporters.py:61](../apps/finance/engines/exporters.py#L61) | "Giới hạn theo user và khoảng thời gian", "kiểm tra tên/định dạng file" |
| G13 | `SpendingStructureAPIView` chạy cả `RiskClassifier` + RF + MLP chỉ để lấy một phép `groupby` ([analytics_views.py:168](../apps/finance/views/analytics_views.py#L168)). Swagger chưa mô tả envelope `{success, data}`, lỗi 400/401, ví dụ; `AnomalyItemSerializer.note` không `allow_blank`. | | "Response đúng schema", "Swagger" |
| G14 | Route trùng lặp: 3 URL cho burn-rate, 2 URL cho anomaly (Postman đang dùng `burn-rate-forecast`, `detect-anomalies`). | [urls.py](../apps/finance/urls.py) | API matrix 6 API |
| G15 | `RandomForest` + `MLPClassifier` cho risk label không có script train, không có dữ liệu nhãn, không có đánh giá → không tái lập, không giải thích được. | `artifacts/risk_rf_classifier.joblib`, `deep_mlp_risk.joblib` | "Ghi rõ model/threshold/version để demo tái lập" |

**Kết luận**: giữ lại phần tốt (cấu trúc ABC + Template Method, Strategy `SavingStrategy` & `BaseReportExporter`, Repository có lọc ngày), **viết lại phần lõi tính toán** để đúng phương pháp, có contract và có test với dữ liệu kiểm soát.

---

## 2. Chiến Lược Kỹ Thuật Python & Framework

### 2.1. Bảng framework/thư viện — dùng gì, để làm gì, làm thế nào

Không thêm thư viện mới; mọi thứ đã có trong [requirements.txt](../requirements.txt).

| Thư viện | Mục đích trong Module 5 | Cách dùng cụ thể | Không dùng để |
| :--- | :--- | :--- | :--- |
| **Django ORM** | Truy vấn lịch sử theo `user_id` + khoảng ngày; ghi `is_anomaly`, `BudgetAlertLog` | Chỉ trong `repositories/`: `.filter(user_id=..., transaction_date__range=...)`, `.values(...)`, `.select_related`, `bulk_update` | Không import trong `engines/` |
| **Django REST Framework** | View mỏng, xác thực JWT, phân quyền, validate query param | `APIView` + `Serializer` cho query (`AnalyticsQuerySerializer`), `IsStudentOwner`, `APIResponse.success()` | Không chứa logic tính toán |
| **drf-spectacular** | Tài liệu Swagger/OpenAPI 3 | `@extend_schema(parameters=..., responses={200: ..., 400: ..., 401: ...}, examples=[OpenApiExample(...)])`, envelope serializer | |
| **Pandas** | Chuẩn hóa chuỗi thời gian & thống kê theo nhóm | `pd.to_datetime(...).dt.tz_convert("Asia/Ho_Chi_Minh")`, `resample("D").sum()`, `reindex(pd.date_range(...), fill_value=0)`, `groupby(...).transform("median")`, `ewm(span=7)`, `pivot_table` | Không lặp `iterrows()` cho phép tính (chỉ khi xuất kết quả) |
| **NumPy** | Toán học vector hóa | `np.median`, `np.percentile`, `np.polyfit` (baseline hồi quy), `np.clip`, `np.isfinite` | |
| **scikit-learn** | Hồi quy kháng nhiễu cho burn rate; (tùy chọn) IsolationForest đa biến | `HuberRegressor().fit(X_day_index, y_cumulative)` **theo từng user, từng request** (≤ 60 điểm, < 5 ms); `LinearRegression` để so sánh | Không dùng mô hình 1 chiều thay cho IQR |
| **joblib** | Nạp artifact đã train offline (nếu giữ IsolationForest đa biến / RF) | `joblib.load(path)` trong `ModelRegistry` | Không đóng gói "trọng số viết tay" thành model |
| **openpyxl / csv** | Xuất báo cáo | `csv.writer` + BOM `utf-8-sig`; `Workbook` 2 sheet (Giao dịch, Tổng hợp) | |
| **pytest + pytest-django** | Unit test engine thuần, service test, API test | `@pytest.mark.parametrize`, fixture builder, `pytest.approx`, `django_assert_max_num_queries`, `tmp_path` | |
| **zoneinfo** (stdlib) | Ranh giới ngày theo giờ Việt Nam | `ZoneInfo("Asia/Ho_Chi_Minh")` truyền vào engine (không đọc từ settings) | |
| **decimal** (stdlib) | Tiền tệ ở biên vào/ra | Repository trả `Decimal`; engine chuyển `float` để tính; kết quả tiền làm tròn `quantize(Decimal("1"))` (VNĐ không có xu) | |
| **dataclasses, enum, typing, abc** (stdlib) | Contract dữ liệu, trạng thái, interface | Xem §2.2 | |
| **logging** (stdlib) | Log cảnh báo anomaly có cấu trúc, phục vụ giải trình | `logger = logging.getLogger("finance.analytics")`, `logger.info("anomaly_flagged", extra={...})` | |

### 2.2. Kỹ thuật Python sẽ thể hiện (mỗi kỹ thuật có lý do sử dụng)

| Kỹ thuật | Đặt ở đâu | Vì sao dùng (lý do để giải trình) |
| :--- | :--- | :--- |
| `abc.ABC` + `@abstractmethod` | `BaseFinancialAnalyzer`, `SavingStrategy`, `BaseReportExporter` | Ép lớp con cài đủ `preprocess` / `compute`; không khởi tạo được lớp cha (có test chứng minh) |
| **Template Method** (`analyze()` cố định thứ tự) | `BaseFinancialAnalyzer.analyze` | Mọi engine chạy đúng pipeline `validate → preprocess → kiểm tra đủ dữ liệu → compute`; lớp con không thể "quên" validate |
| `typing.Generic[TResult]` + `TypeVar(bound=...)` | `BaseFinancialAnalyzer[BurnRateResult]` | IDE/mypy biết `analyze()` của từng engine trả kiểu gì → contract đầu ra rõ |
| `typing.Protocol` | `ModelProvider` (có `get_model(name)`) | Engine phụ thuộc *hành vi*, không phụ thuộc lớp cụ thể → test truyền `FakeModelProvider`, không cần file `.joblib` |
| `@dataclass(frozen=True, slots=True)` | `BurnRateResult`, `AnomalyFinding`, `HealthScoreResult`, `EngineMeta` | Kết quả bất biến (không bị View sửa nhầm), so sánh `==` dễ trong test, `slots` tiết kiệm bộ nhớ |
| `enum.Enum` kế thừa `str` | `AnalysisStatus`, `RiskLevel`, `BurnMethod` | Không dùng "chuỗi ma thuật"; serialize JSON trực tiếp |
| `ClassVar` | `name`, `version`, `required_columns`, `min_samples` | Metadata của engine gắn với lớp, phục vụ version hóa kết quả |
| `@property` (read-only) | `config`, `version` | Encapsulation: đọc được, không gán được |
| `@classmethod` factory | `BurnRateConfig.default()`, `Result.insufficient(...)` | Tạo đối tượng chuẩn ở một chỗ duy nhất |
| `functools.cache` / Singleton có khóa `threading.Lock` | `ModelRegistry` | Nạp `.joblib` 1 lần/process và chia sẻ giữa các request (lý do thực tế: tránh đọc đĩa mỗi request) — **chỉ giữ nếu còn artifact thật cần nạp** (§10) |
| Dependency Injection qua `__init__` | `AnalyticsService(transaction_repo, wallet_repo, ...)` | Test service với repo giả; View không tự `new` engine |
| Custom exception kế thừa `ValueError` | `engines/exceptions.py`: `InvalidEngineInputError` | Engine báo lỗi bằng exception Python thuần; Service dịch sang `DomainValidationException` (HTTP 400) |
| Pandas vector hóa (`groupby().transform`, `ewm`, `reindex`) | `preprocessing.py`, engine | Nhanh, ngắn, đúng tinh thần "Kỹ thuật lập trình Python" thay vì vòng lặp |
| Module `ast` trong test | `tests/engines/test_engine_isolation.py` | Tự động chứng minh `engines/` không import `django`/`rest_framework` |

### 2.3. Pattern đã cân nhắc và **không** dùng (để trả lời "tại sao không")

| Pattern | Lý do không dùng |
| :--- | :--- |
| Registry tự đăng ký lớp con qua `__init_subclass__` | Chỉ có 3 engine, Service gọi trực tiếp; thêm registry không giải quyết vấn đề nào → vi phạm tiêu chí "pattern hình thức" |
| Factory cho engine | Constructor đơn giản, không có logic chọn lớp; Factory chỉ thêm 1 tầng gián tiếp |
| Observer/Signal cho cảnh báo anomaly | Luồng ghi cảnh báo cần nằm trong `@transaction.atomic` của Service; signal làm luồng khó theo dõi khi demo |
| Singleton cho engine | Engine **không có trạng thái dùng chung** (stateless, config qua constructor) → tạo mới mỗi request là đúng và an toàn luồng |

---

## 3. Kiến Trúc Đích

### 3.1. Luồng xử lý

```text
HTTP GET /api/v1/analytics/burn-rate/?reference_date=2026-11-23&lookback_days=30
   │
   ▼
View (analytics_views.py)          ← chỉ: parse/validate query bằng Serializer, gọi Service, trả APIResponse
   │  user_id = request.user.id   (KHÔNG bao giờ lấy user_id từ query)
   ▼
AnalyticsService (services/analytics_service.py)
   │  1. Repository lấy dữ liệu theo user + khoảng thời gian (Decimal, datetime aware)
   │  2. Khởi tạo engine với config + reference_date + timezone
   │  3. engine.analyze(records) -> Result (dataclass)
   │  4. (anomaly scan) ghi is_anomaly + BudgetAlertLog trong @transaction.atomic
   ▼
Engine (engines/*.py — Python thuần)
   validate (validation.py) → preprocess (preprocessing.py) → đủ dữ liệu? → compute → Result
```

### 3.2. Cây thư mục sau khi hoàn thành

```text
apps/finance/engines/
├── __init__.py              # export công khai
├── contracts.py             # [MỚI] dataclass input/output, Enum trạng thái, EngineMeta
├── exceptions.py            # [MỚI] InvalidEngineInputError (Python thuần)
├── validation.py            # [MỚI] validate_transactions(): cột bắt buộc, kiểu, amount > 0, ngày hợp lệ
├── preprocessing.py         # [MỚI] to_local_daily_series(), split_fixed_variable()
├── base_analyzer.py         # [SỬA] BaseFinancialAnalyzer(ABC, Generic[TResult]) — Template Method
├── burn_rate_engine.py      # [VIẾT LẠI] BurnRateForecaster
├── anomaly_engine.py        # [VIẾT LẠI] SpendingAnomalyDetector (robust z + IQR theo danh mục)
├── health_score.py          # [MỚI] FinancialHealthScorer (thành phần + trọng số minh bạch)
├── risk_classifier.py       # [GIỮ] SavingStrategy + 2 chiến lược (chỉ còn phần Strategy)
├── model_registry.py        # [SỬA] nhận artifact_dir qua constructor, không import django
└── exporters.py             # [SỬA] chống CSV injection, sheet tổng hợp
apps/finance/repositories/transaction_repo.py   # [SỬA] get_expense_history(user_id, start, end)
apps/finance/repositories/budget_repo.py        # [SỬA] get_month_budget_limit, alert idempotent
apps/finance/services/analytics_service.py      # [MỚI] AnalyticsService
apps/finance/serializers/analytics_serializers.py  # [SỬA] Query serializers + envelope + kết quả mới
apps/finance/views/analytics_views.py           # [SỬA] 6 view mỏng
apps/finance/views/web_views.py                 # [SỬA] dùng AnalyticsService
scripts/evaluate_burn_rate.py                   # [MỚI] backtest baseline vs hồi quy trên seed (tái lập)
tests/engines/                                  # [MỚI] unit test thuần cho engine
tests/test_analytics_service.py, tests/test_analytics_api.py
docs/analytics_engine_contracts.md              # [MỚI] contract engine (đầu ra W4.01)
docs/analytics_engine_explained.md              # [MỚI] file giải thích cuối cùng + case study (§11)
```

---

## 4. W4.01 — Khung `BaseFinancialAnalyzer` & Contract Engine

**Mục tiêu**: interface rõ, engine độc lập HTTP/Django, contract đầu vào/đầu ra được viết thành code (dataclass) và tài liệu.

### 4.1. Contract đầu vào chung (`TransactionRecord`)

Engine nhận `Sequence[Mapping]` hoặc `pd.DataFrame` với các cột:

| Cột | Kiểu | Bắt buộc | Quy tắc validate |
| :--- | :--- | :-: | :--- |
| `id` | `str`/`UUID` | ✓ | Không rỗng, không trùng |
| `amount` | `Decimal`/số | ✓ | Ép được sang số, hữu hạn, `> 0` |
| `transaction_date` | `datetime` aware | ✓ | Parse được; nếu naive → coi là giờ VN và ghi `warning` |
| `category_id`, `category__name` | `str` | – | Thiếu → nhóm `"UNCATEGORIZED"` |
| `category__is_essential` | `bool` | – | Thiếu → `True` (giả định thận trọng) + `warning` |
| `is_fixed` | `bool` | – | Service đánh dấu từ `RecurringBill.category_id` (§5) |
| `is_anomaly` | `bool` | – | Dùng cho Health Score |

Quy tắc: **danh sách rỗng là hợp lệ** (trả `status=INSUFFICIENT_DATA`), **dữ liệu sai kiểu là không hợp lệ** (ném `InvalidEngineInputError`, liệt kê dòng lỗi).

### 4.2. Contract đầu ra chung

```python
# engines/contracts.py
class AnalysisStatus(str, Enum):
    OK = "OK"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    ZERO_BURN = "ZERO_BURN"
    NON_POSITIVE_BALANCE = "NON_POSITIVE_BALANCE"

@dataclass(frozen=True, slots=True)
class EngineMeta:
    engine: str                 # "burn_rate_forecaster"
    version: str                # "2.0.0" — tăng khi đổi công thức/ngưỡng
    method: str                 # "huber_cumulative" | "mean_baseline" | "robust_z+iqr"
    params: Mapping[str, Any]   # ngưỡng đã dùng, ví dụ {"z_threshold": 3.5}
    reference_date: date
    window_start: date | None
    window_end: date | None
    n_input_rows: int
    warnings: tuple[str, ...] = ()

@dataclass(frozen=True, slots=True)
class AnalysisResult:
    status: AnalysisStatus
    meta: EngineMeta
    def to_dict(self) -> dict[str, Any]: ...   # asdict + date.isoformat + Enum.value
```

### 4.3. Interface `BaseFinancialAnalyzer`

```python
TResult = TypeVar("TResult", bound=AnalysisResult)

class BaseFinancialAnalyzer(ABC, Generic[TResult]):
    name: ClassVar[str]
    version: ClassVar[str]
    required_columns: ClassVar[frozenset[str]] = frozenset({"id", "amount", "transaction_date"})

    def __init__(self, *, reference_date: date, tz: tzinfo = VN_TZ) -> None:
        self._reference_date = reference_date      # bắt buộc truyền → tái lập được, không date.today()
        self._tz = tz

    # ---- Template Method: lớp con KHÔNG override ----
    def analyze(self, records: Sequence[Mapping[str, Any]] | pd.DataFrame) -> TResult:
        df = validate_transactions(records, self.required_columns, tz=self._tz)
        df = self.preprocess(df)
        if not self.has_enough_data(df):
            return self.insufficient_result(df)
        return self.compute(df)

    def export_report(self, result: TResult) -> dict[str, Any]:
        """Chuẩn hóa kết quả thành dict JSON-safe (dùng chung cho API, export, log)."""
        return result.to_dict()

    # ---- Hook bắt buộc ----
    @abstractmethod
    def preprocess(self, df: pd.DataFrame) -> pd.DataFrame: ...
    @abstractmethod
    def has_enough_data(self, df: pd.DataFrame) -> bool: ...
    @abstractmethod
    def insufficient_result(self, df: pd.DataFrame) -> TResult: ...
    @abstractmethod
    def compute(self, df: pd.DataFrame) -> TResult: ...
```

**Thiết kế quan trọng — engine stateless**: config nằm ở constructor, dữ liệu truyền vào `analyze()`. Lý do: một engine dùng lại được cho nhiều tập dữ liệu, an toàn luồng, test đơn giản, khớp chữ ký `analyze(dataframe)` trên Class Diagram. Bỏ các thuộc tính trạng thái `_raw_data`, `_is_preprocessed`, `_last_report` và bỏ `run_inference()`/`run()` (đổi caller sang `analyze()`).

### 4.4. Model Registry — giữ hay bỏ Singleton?

- **Có nhu cầu dùng chung thực tế** chỉ khi còn artifact phải `joblib.load` (đọc đĩa + unpickle tốn chi phí, mô hình read-only → chia sẻ an toàn giữa request).
- Sửa: `ModelRegistry(artifact_dir: Path)` nhận đường dẫn qua constructor; thêm `artifact_manifest.json` (tên, version, sha256, features, ngày train, script train). Hàm `get_default_registry()` đặt ở `services/` (đọc `settings.BASE_DIR`) được bọc `functools.cache` → một instance/process, không cần `__new__` phức tạp.
- Engine nhận `model_provider: ModelProvider | None` (Protocol). Nếu sau §10 nhóm quyết định bỏ hết artifact → **xóa registry** và ghi lý do trong tài liệu (đây cũng là một câu trả lời tốt khi vấn đáp).

### 4.5. Test W4.01 (`tests/engines/test_base_analyzer.py`, `test_validation.py`, `test_engine_isolation.py`)

| Test | Chứng minh |
| :--- | :--- |
| `test_cannot_instantiate_abstract_base` | `TypeError` khi `BaseFinancialAnalyzer(...)` |
| `test_subclass_missing_compute_raises_type_error` | Lớp con thiếu hook không khởi tạo được |
| `test_analyze_calls_hooks_in_order` | Spy subclass ghi thứ tự `validate→preprocess→has_enough_data→compute` |
| `test_empty_input_returns_insufficient_not_exception` | `[]` → `status=INSUFFICIENT_DATA` |
| `@parametrize test_invalid_rows_raise` | `amount="abc"`, `amount=-5`, `amount=NaN`, thiếu `transaction_date`, ngày `"2026-13-40"`, `id` trùng → `InvalidEngineInputError` có chỉ số dòng |
| `test_naive_datetime_assumed_local_with_warning` | Có `warning` trong `meta.warnings` |
| `test_result_is_frozen_and_json_safe` | Gán thuộc tính → `FrozenInstanceError`; `json.dumps(result.to_dict())` không lỗi |
| `test_engines_do_not_import_django` | Duyệt `ast` mọi file `engines/*.py`, không có `import django`/`rest_framework` |

**DoD W4.01**: các test trên xanh; [docs/analytics_engine_contracts.md](analytics_engine_contracts.md) mô tả input/output/status của 3 engine; Class Diagram trang 03 cập nhật (§11.2).

---

## 5. W4.02 — Burn-Rate Forecaster

**Mục tiêu**: dự báo ngày cạn ví và hạn mức chi/ngày **có ý nghĩa**, không trả ngày vô lý khi thiếu dữ liệu.

### 5.1. Input

- Giao dịch `EXPENSE` của user trong cửa sổ `[reference_date − lookback_days + 1, reference_date]` (mặc định `lookback_days = 30`), lấy qua `TransactionRepository.get_expense_history(user_id, start, end)`.
- `current_balance`: tổng số dư các ví đang hoạt động (`WalletRepository.get_total_balance`).
- `fixed_category_ids`: danh mục gắn với `RecurringBill` đang hoạt động; `pending_fixed_bills`: tổng hóa đơn định kỳ `PENDING` có `due_day` từ hôm nay đến cuối tháng.

### 5.2. Tiền xử lý (`preprocessing.py`)

1. `transaction_date` → `tz_convert("Asia/Ho_Chi_Minh")` → `.dt.normalize()` (sửa G4).
2. Tách `is_fixed` (danh mục cố định) khỏi chi tiêu biến đổi (sửa G7).
3. `resample("D").sum()` rồi **`reindex(pd.date_range(window_start, reference_date, freq="D"), fill_value=0)`** → ngày không chi tiêu = 0, kể cả các ngày cuối cửa sổ (sửa G5).
4. Đặc trưng: `daily_variable`, `cumulative_variable`, `ewm_7 = daily.ewm(span=7, adjust=False).mean()`.

### 5.3. Phương pháp (so sánh baseline với hồi quy)

| Mã phương pháp | Công thức | Giả định | Khi nào dùng |
| :--- | :--- | :--- | :--- |
| `mean_baseline` | `burn = mean(daily_variable)` trên cửa sổ | Thói quen chi ổn định | Dự phòng khi 7 ≤ số ngày quan sát < 14 |
| `ewm_baseline` | `burn = ewm_7[-1]` | Gần đây quan trọng hơn | Báo cáo kèm để so sánh |
| `huber_daily_trend` | Fit `HuberRegressor` trên `(day_index, daily_variable)`; `burn = max(predict(ngày cuối), 0)` | Mức chi "điển hình" theo ngày + xu hướng tăng/giảm nhẹ; ngày chi đột biến (một lần) bị Huber giảm trọng số | **Mặc định** khi ≥ 14 ngày quan sát |
| `linear_daily_trend` | `LinearRegression` trên `(day_index, daily_variable)` | Như trên nhưng nhạy ngoại lai | Chỉ để so sánh trong backtest |

- **Không fit trên chuỗi lũy kế**: một ngày chi đột biến ở chuỗi ngày trở thành một *bậc thang* ở chuỗi lũy kế, làm dịch toàn bộ các điểm sau nó, nên Huber không coi đó là ngoại lai. Đã kiểm chứng: 30 ngày × 50.000đ + 1 ngày thêm 1.500.000đ → Huber trên lũy kế cho slope 121.995, linear cho 125.083 (đều sai). Huber trên chuỗi ngày cho **50.000**, linear cho 104.839, mean là 100.000.
- Hạn chế đã biết: với kiểu chi cách ngày (50.000đ / 0đ xen kẽ), Huber cho 22.583 trong khi mean là 25.000, tức ước lượng thấp hơn khoảng 10%. Ghi điều này vào phần giới hạn và để backtest quyết định.
- Đây là **ước lượng trên chuỗi của chính user** (≤ 60 điểm, fit chỉ mất vài mili giây), không phải "huấn luyện mô hình" trong luồng serving → không vi phạm nguyên tắc "load-only" vốn áp dụng cho mô hình học trên toàn bộ cohort. Bỏ `burn_rate_huber.joblib` (G1).
- Giả định cần nói rõ: burn rate đo mức chi **điển hình**; khoản mua lớn một lần do Anomaly Detector cảnh báo riêng, không bị "trải đều" vào dự báo hằng ngày.
- `scripts/evaluate_burn_rate.py`: với từng SV seed, dùng 23 ngày đầu để ước lượng, 7 ngày cuối làm tập kiểm tra → in **MAE/MAPE** của 4 phương pháp ra bảng Markdown (`--seed 221`, tái lập). Kết quả dán vào `analytics_engine_explained.md` làm bằng chứng chọn phương pháp.

### 5.4. Output (`BurnRateResult`)

```text
status, meta(method, version, params, warnings...)
current_balance, pending_fixed_bills, available_balance = current_balance − pending_fixed_bills
days_observed, active_spending_days
daily_burn_rate (biến đổi), fixed_costs_in_window, method_comparison {mean, ewm, huber}
days_until_exhaustion   = floor(available_balance / daily_burn_rate)
predicted_exhaustion_date = reference_date + days_until_exhaustion
remaining_days_in_month (tính cả hôm nay)
recommended_daily_limit = max(available_balance − safety_buffer, 0) / remaining_days_in_month
is_burn_rate_critical   = predicted_exhaustion_date < ngày cuối tháng
daily_trend (14 ngày gần nhất: daily_variable, ewm_7)
assumptions: list[str]   # câu chữ giải thích để hiển thị/demo
```

### 5.5. Bảng xử lý trường hợp biên (quy tắc đã chốt)

| Điều kiện | `status` | `predicted_exhaustion_date` | `recommended_daily_limit` |
| :--- | :--- | :--- | :--- |
| `days_observed < 7` hoặc `active_spending_days < 3` | `INSUFFICIENT_DATA` | `null` | `available_balance / remaining_days` (vẫn hữu ích) |
| `available_balance ≤ 0` | `NON_POSITIVE_BALANCE` | `reference_date` | `0` |
| `daily_burn_rate ≤ 0` (không chi biến đổi trong cửa sổ) | `ZERO_BURN` | `null` | `available_balance / remaining_days` |
| Ngày cạn > `reference_date + 365` | `OK` + warning `"beyond_horizon"` | `null` | bình thường |
| Hồi quy cho slope âm/NaN | rơi về `mean_baseline` + warning | theo baseline | bình thường |

### 5.6. Test W4.02 (`tests/engines/test_burn_rate.py`) — dữ liệu kiểm soát, kết quả tính tay

| Test | Dữ liệu | Kỳ vọng tính tay |
| :--- | :--- | :--- |
| `test_constant_spend_exact_forecast` | 30 ngày × 50.000đ, số dư 1.000.000đ, ref = 10/11/2026, `safety_buffer = 0` | burn = 50.000; cạn sau 20 ngày → `2026-11-30`; limit = 1.000.000/21 ≈ 47.619; `is_burn_rate_critical = False` (cạn đúng ngày cuối tháng) |
| `test_zero_days_are_filled` | 50.000đ cách ngày trong 30 ngày | burn = 25.000 (không phải 50.000) |
| `test_trailing_idle_days_reduce_burn` | Chi 15 ngày đầu, 15 ngày cuối không chi | burn tính trên 30 ngày |
| `test_fixed_ktx_bill_excluded` | Như test 1 + 450.000đ tiền phòng ngày 3 | burn vẫn = 50.000; `fixed_costs_in_window = 450.000` |
| `test_pending_bill_reduces_available_balance` | Hóa đơn 450.000đ PENDING | `available_balance = balance − 450.000` |
| `test_single_spike_huber_robust` | 30 × 50.000, ngày thứ 16 thêm 1.500.000 | `huber_daily_trend ≈ 50.000` (sai số < 1%), `linear_daily_trend ≈ 104.839`, `mean = 100.000` |
| `@parametrize test_edge_statuses` | 1 giao dịch / số dư 0 / số dư âm / không chi | đúng `status` & cột theo bảng 5.5 |
| `test_vn_timezone_day_boundary` | Giao dịch 06:30 giờ VN ngày 05/11 | nằm ở ngày 05/11, không phải 04/11 |
| `test_deterministic` | chạy 2 lần, đảo thứ tự input | kết quả `==` |
| `test_seed_student_24520001_reasonable` | Dữ liệu CSV seed | ngày cạn ≥ ref; limit > 0; `status=OK` |

**DoD W4.02**: test xanh; backtest in bảng MAE; mọi trường hợp biên trả đúng `status`; mục "Burn-rate" trong file giải thích có công thức + giả định + giới hạn.

---

## 6. W4.03 — Spending Anomaly Detector & Financial Health Score

### 6.1. Nhóm so sánh (feature/grouping)

- Đặc trưng chính: `amount` của giao dịch `EXPENSE`, **so trong cùng `(user, category)`** — trà sữa so với trà sữa, cơm so với cơm (sửa G8).
- Phân cấp dự phòng khi ít mẫu:
  1. `n_category ≥ 8` → dùng phân phối danh mục.
  2. Ngược lại nếu `n_user ≥ 20` → dùng phân phối toàn bộ chi tiêu của user, ghi `comparison_group="user_all"`.
  3. Ngược lại → **không gắn cờ**, `status=INSUFFICIENT_DATA`.
- Khoản cố định (`is_fixed`) **không xét** anomaly (tiền phòng 450.000đ là có kế hoạch).

### 6.2. Thuật toán baseline (mặc định, giải thích được)

- **Robust (modified) Z-Score** — Iglewicz & Hoaglin: `M = 0.6745 · (x − median) / MAD`; ngưỡng `M ≥ 3.5`. Median/MAD không bị chính ngoại lai kéo lệch (tránh *masking*).
- **IQR Tukey fence**: `x > Q3 + 1.5 · IQR`.
- **Quy tắc gắn cờ (đã duyệt)**: `is_anomaly = (M ≥ 3.5) AND (x > Q3 + 1.5·IQR) AND (x ≥ min_amount)` với `min_amount = 100.000đ` → cần **cả hai** phép thử đồng ý, và bỏ qua khoản nhỏ không đáng cảnh báo. Chỉ xét **đuôi trên** (chi ít bất thường không phải rủi ro).
- `MAD = 0` (hơn nửa nhóm cùng một số tiền, ví dụ 15 bữa cơm đều 40.000đ): **không** dùng robust z (chia cho 0) và **không** dùng `meanAD` thay thế, vì meanAD bị chính ngoại lai kéo lên (đã kiểm chứng: 3 khoản 0,9–1 triệu chỉ đạt M = 2,88–3,21, dưới ngưỡng). Luật dự phòng: `x > Q3 + 1.5·IQR` **và** `x ≥ 3 × median` **và** `x ≥ min_amount`, ghi warning `"mad_zero_fallback"`.
- `anomaly_score` lưu vào DB = `M` (làm tròn 2 chữ số).

**IsolationForest**: không nằm trong luồng mặc định. Chỉ đưa vào như thử nghiệm khi có ≥ 3 đặc trưng (`amount`, `hour`, `weekday`, tần suất danh mục) và ≥ 200 giao dịch/user, train offline có script + seed; kết quả chỉ để tham khảo (G2).

### 6.3. Output (`AnomalyResult`)

```text
status, meta(method="robust_z+iqr", version="anomaly-2.0.0", params{z_threshold, iqr_k, min_amount, min_group_size})
total_analyzed, anomaly_count
groups: [{category, n, median, mad, q1, q3, upper_fence, comparison_group}]
anomalies: [{id, amount, category, transaction_date, robust_z, upper_fence, comparison_group,
             reason: "Khoản 1.450.000đ gấp 29,3 lần trung vị danh mục 'Giải trí & Trà sữa' (49.500đ), vượt ngưỡng IQR {upper_fence}đ"}]
# (câu reason là mẫu minh họa: trung vị 49.500đ lấy từ seed 24520001, upper_fence điền khi chạy thật)
```

Trường `reason` sinh tự động → **giải thích được vì sao giao dịch bị gắn cờ** (tiêu chí nghiệm thu).

### 6.4. Ghi `is_anomaly` & cảnh báo (trong `AnalyticsService.scan_anomalies`, `@transaction.atomic`)

1. Chạy detector trên lịch sử trong khoảng thời gian được chọn.
2. `new_ids = flagged_ids − ids đã có is_anomaly=True` → chỉ cập nhật & cảnh báo giao dịch **mới** (idempotent, sửa G11).
3. `bulk_update(is_anomaly, anomaly_score)` qua Repository.
4. Mỗi giao dịch mới bị gắn cờ → 1 `BudgetAlertLog(alert_type=ANOMALY, transaction_id=..., message=reason + version)`; kiểm tra trùng `(transaction_id, ANOMALY)` trước khi tạo.
5. `logger.info("anomaly_flagged", extra={"user_id", "transaction_id", "robust_z", "version"})`.
6. Đường real-time khi tạo giao dịch (`TransactionService.record_transaction`) dùng cùng detector qua `evaluate_candidate(history, candidate)` — lịch sử **không chứa** chính giao dịch đó.

### 6.5. Financial Health Score (`health_score.py`)

Tính trên **tháng của `reference_date`** (sửa G3). Mỗi thành phần chuẩn hóa về 0–100, tổng có trọng số:

| Thành phần | Trọng số | Công thức điểm thành phần (0–100) | Ý nghĩa |
| :--- | :-: | :--- | :--- |
| Tuân thủ ngân sách (`budget_pace`) | 30% | `pace = spent_mtd / (budget · elapsed_days / days_in_month)`; điểm = `100` nếu `pace ≤ 1`, giảm tuyến tính về `0` khi `pace = 2` | Chi có nhanh hơn tiến độ tháng không |
| Thời gian sống của ví (`runway`) | 30% | `min(days_until_exhaustion / remaining_days_in_month, 1) · 100`; `NON_POSITIVE_BALANCE` → 0 | Có trụ được đến cuối tháng không (lấy từ BurnRateResult) |
| Cơ cấu chi (`essential_mix`) | 20% | `non_ess = tỷ lệ không thiết yếu`; điểm = `100` nếu `≤ 30%` (quy tắc 50/30/20), về `0` khi `≥ 70%` | Kỷ luật chi tiêu |
| Tần suất bất thường (`anomaly_rate`) | 10% | `100 · (1 − min(anomaly_rate / 0.10, 1))` | Chi đột biến lặp lại |
| Dòng tiền (`cashflow`) | 10% | `(income_mtd − expense_mtd) / income_mtd` kẹp `[−1, 0.2]` → ánh xạ tuyến tính `0..100` | Có để dành không |

- `score = round(Σ wᵢ · sᵢ)`; dải: **≥ 75 `SAFE`**, **50–74 `WARNING`**, **< 50 `HIGH_RISK_BROKE`**.
- Thành phần thiếu dữ liệu (ví dụ chưa có ngân sách tháng) → loại khỏi tổng và **chuẩn hóa lại trọng số**, ghi warning — không âm thầm cho 100 điểm.
- Output trả **breakdown** từng thành phần (giá trị thô, điểm, trọng số, đóng góp) → giải thích được điểm.
- `SavingStrategy` (Strategy Pattern) giữ nguyên, chọn theo `risk_level`.
- RF/MLP (G15): xem quyết định §10.

### 6.6. Test W4.03

| Test | Chứng minh |
| :--- | :--- |
| `test_normal_data_no_flags` | 20 khoản 35–45k cùng danh mục → 0 anomaly |
| `test_single_outlier_flagged_with_reason` | thêm 950k → đúng 1 cờ, `reason` chứa trung vị và ngưỡng |
| `test_masking_three_outliers_still_flagged` | 14 khoản 35.000–48.000đ + 900k, 950k, 1.000k: z cổ điển = 2,01 / 2,16 / 2,30 (đều < 2,5, bị bỏ sót); robust M = 144,5 / 152,9 / 161,4, rào IQR = 59.000 → cả 3 bị gắn cờ |
| `test_cross_category_no_false_positive` | 1 khoản học phí 1.050.000đ giữa nhiều giao dịch học phí ~800k → không cờ; còn so toàn cục sẽ cờ |
| `@parametrize test_small_sample_never_flags` | n = 0, 1, 3, 7 → `INSUFFICIENT_DATA`, 0 cờ |
| `test_mad_zero_fallback` | 15 × 40.000 + 200.000: MAD = 0, rào IQR = 40.000, 200.000 ≥ 3 × 40.000 → được cờ, có warning `mad_zero_fallback` |
| `test_fixed_cost_ignored` | tiền phòng 450k không bị cờ |
| `test_below_min_amount_not_flagged` | 60k giữa các khoản 10k → không cờ |
| `test_stability_shuffle_and_append_normal` | đảo thứ tự / thêm 1 khoản bình thường → tập cờ không đổi |
| `test_scan_idempotent` (DB) | gọi `scan_anomalies` 2 lần → số alert không tăng |
| `test_health_score_components_and_weights` | dữ liệu kiểm soát → từng thành phần đúng giá trị tính tay; tổng trọng số = 1 |
| `test_health_score_uses_current_month_only` | dữ liệu tháng trước không ảnh hưởng `budget_pace` |
| `@parametrize test_health_bands` | điểm 80/60/30 → `SAFE/WARNING/HIGH_RISK_BROKE` |

**DoD W4.03**: test xanh; mọi tham số (`z_threshold`, `iqr_k`, `min_amount`, `min_group_size`, trọng số) là hằng có tên trong code và xuất hiện trong `meta.params`; `version` được ghi vào alert.

---

## 7. W4.04 — Analytics REST API

### 7.1. API matrix (6 API của Module 5)

| # | Method & Path (`/api/v1/`) | Query | Service | Response `data` |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `GET analytics/burn-rate/` | `reference_date?`, `lookback_days? (7–90, mặc định 30)` | `forecast_burn_rate` | `BurnRateResult` |
| 2 | `GET analytics/anomalies/` | `start_date?`, `end_date?` | `detect_anomalies` (chỉ đọc) | `AnomalyResult` |
| 3 | `POST analytics/anomalies/scan/` | body: `start_date?`, `end_date?` | `scan_anomalies` (ghi cờ + alert) | `AnomalyResult` + `newly_flagged` |
| 4 | `GET analytics/financial-health/` | `month?`, `year?` | `financial_health` | `HealthScoreResult` + `saving_recommendation` |
| 5 | `GET analytics/spending-structure/` | `start_date?`, `end_date?` | `spending_structure` (Pandas `groupby`/`pivot_table`, không gọi ML) | essential vs non-essential, theo danh mục, theo tuần |
| 6 | `GET analytics/export/` | `export_format=csv\|xlsx`, `start_date?`, `end_date?` | `build_export` | file |

- Route cũ (`burn-rate-forecast`, `cashflow-forecast`, `detect-anomalies`) giữ làm alias, đánh dấu `deprecated=True` trên Swagger cho tới khi cập nhật Postman, rồi xóa (G14).
- `AnalyticsQuerySerializer`: `start_date ≤ end_date`, khoảng ≤ 366 ngày, mặc định 30 ngày gần nhất; `export_format` dùng `ChoiceField`.

### 7.2. View mỏng (mẫu)

```python
class BurnRateForecastAPIView(APIView):
    permission_classes = [IsStudentOwner]

    @extend_schema(parameters=[BurnRateQuerySerializer], responses={200: envelope(BurnRateResultSerializer),
                   400: ErrorEnvelopeSerializer, 401: ErrorEnvelopeSerializer}, examples=[...], tags=["5. Analytics"])
    def get(self, request):
        query = BurnRateQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        result = AnalyticsService().forecast_burn_rate(user_id=request.user.id, **query.validated_data)
        return APIResponse.success(data=result.to_dict(), message="Dự báo burn-rate thành công.")
```

### 7.3. Bảo mật dữ liệu theo user

- `user_id` **luôn** lấy từ `request.user.id`; Serializer không có trường `user_id` → tham số lạ bị bỏ qua.
- Repository mọi hàm analytics đều bắt buộc tham số `user_id` (keyword-only), không có giá trị mặc định.
- Test: 2 user A/B; A gọi 6 API (kể cả thêm `?user_id=<B>`) → không có ID giao dịch nào của B; chưa đăng nhập → 401.

### 7.4. Xuất CSV/Excel

- Tên file: `bao-cao-chi-tieu_{student_code}_{start}_{end}.{csv|xlsx}` — chỉ ký tự ASCII an toàn; header `Content-Disposition` có cả `filename*=UTF-8''...` (RFC 5987).
- Chống CSV/Excel injection: ô văn bản bắt đầu bằng `= + - @ \t \r` được thêm tiền tố `'`.
- Excel 2 sheet: `GiaoDich` và `TongHop` (tổng chi, thiết yếu/không thiết yếu, burn rate, health score, `engine_version`).
- Test: đúng `Content-Type`, đúng tên file, đọc lại bằng `csv`/`openpyxl` → số dòng = số giao dịch trong khoảng; ghi chú `=HYPERLINK(...)` bị vô hiệu hóa.

### 7.5. Swagger

- Envelope `{"success", "status", "message", "data"}` cho 200 và `{"success": false, "error_code", "message", "error"}` cho 400/401.
- Mỗi endpoint có `summary`, `description` (phương pháp + giới hạn 1–2 câu), `OpenApiExample` lấy từ dữ liệu seed `24520001`.
- Test `test_schema_generates_without_warnings`: gọi `/api/schema/` → 200, có đủ 6 operation.

### 7.6. Test W4.04 (`tests/test_analytics_service.py`, `tests/test_analytics_api.py`)

| Test | Chứng minh |
| :--- | :--- |
| `test_api_matches_service_output` | `response.data["data"] == AnalyticsService().forecast_burn_rate(...).to_dict()` (tiêu chí "kết quả khớp service test") |
| `test_date_range_filters_history` | giao dịch ngoài khoảng không được tính |
| `@parametrize test_invalid_query_returns_400` | `start_date > end_date`, `lookback_days=0`, `export_format=pdf` |
| `test_other_user_data_never_leaks` | §7.3 |
| `test_unauthenticated_401` | 6 endpoint |
| `test_spending_structure_no_ml_models_loaded` | monkeypatch registry → không bị gọi |
| `test_query_count_bounded` | `django_assert_max_num_queries(5)` cho burn-rate (chống N+1) |
| `test_export_filename_and_injection` | §7.4 |

**DoD W4.04**: 6 endpoint gọi được trên Swagger với user seed; response đúng schema; test service ↔ API khớp; Postman cập nhật route mới.

---

## 8. Case Study — Vấn Đề Thật & Cách Giải Quyết

Mỗi case study dùng trong demo/vấn đáp theo khuôn: **Bối cảnh → Vì sao sai → Giải pháp → Kỹ thuật Python → Test chứng minh**.

### CS01 — "1 giao dịch đã dám dự báo ngày cạn ví"
- **Bối cảnh**: SV mới đăng ký, mới ghi 1 khoản cơm 40.000đ, số dư 2.000.000đ.
- **Vì sao sai**: code cũ lấy trung bình 1 ngày = 40.000đ → "cạn ví sau 50 ngày" với độ tin cậy giả.
- **Giải pháp**: ngưỡng `days_observed ≥ 7` và `active_spending_days ≥ 3`; dưới ngưỡng → `INSUFFICIENT_DATA`, ngày cạn = `null`, vẫn trả `recommended_daily_limit` dựa trên số dư.
- **Kỹ thuật**: Template Method `has_enough_data()` + `Result.insufficient()` classmethod.
- **Test**: `test_edge_statuses[single_transaction]`.

### CS02 — Ngày không chi tiêu bị "biến mất"
- **Bối cảnh**: SV về quê 10 ngày cuối, không chi.
- **Vì sao sai**: `resample` dừng ở giao dịch cuối → 10 ngày 0đ không được tính → burn rate cao gấp rưỡi thực tế.
- **Giải pháp**: `reindex(pd.date_range(window_start, reference_date), fill_value=0)`.
- **Test**: `test_trailing_idle_days_reduce_burn`.

### CS03 — Tiền phòng KTX đầu tháng làm "đỏ" cảnh báo
- **Bối cảnh**: ngày 3 trả 450.000đ tiền phòng; 7 ngày đầu tháng burn rate trông như 110.000đ/ngày.
- **Giải pháp**: tách `is_fixed` theo danh mục của `RecurringBill`; burn rate chỉ đo chi **biến đổi**; hóa đơn sắp đến hạn được trừ khỏi số dư khả dụng → vừa không thổi phồng, vừa không bỏ quên khoản phải trả.
- **Test**: `test_fixed_ktx_bill_excluded`, `test_pending_bill_reduces_available_balance`.

### CS04 — Số dư âm/bằng 0 và burn rate bằng 0
- **Giải pháp**: bảng quy tắc §5.5; không chia cho 0; không trả ngày trong quá khứ; vượt 365 ngày → `null` + `beyond_horizon`.
- **Kỹ thuật**: `Enum AnalysisStatus` thay vì `None`/chuỗi tùy ý → frontend xử lý theo trạng thái.
- **Test**: `test_edge_statuses` (parametrize 4 trường hợp).

### CS05 — Lệch múi giờ: bữa sáng 6h30 bị tính vào hôm qua
- **Vì sao sai**: chuẩn hóa ngày theo UTC; 06:30 giờ VN = 23:30 UTC hôm trước.
- **Giải pháp**: `tz_convert(ZoneInfo("Asia/Ho_Chi_Minh"))` trước `normalize()`; timezone truyền vào engine qua constructor (engine không đọc settings).
- **Test**: `test_vn_timezone_day_boundary`.

### CS06 — "Model đã train" thực chất là trọng số viết tay
- **Bằng chứng**: `burn_rate_huber.joblib` có `coef_ = [0.45, 0.55]`, `intercept_ = 0`, không có script train.
- **Vì sao là vấn đề**: vấn đáp hỏi "train trên dữ liệu nào, đánh giá thế nào?" sẽ không trả lời được → đúng loại "pattern hình thức" bị trừ điểm.
- **Giải pháp**: thay bằng hồi quy Huber fit trên chuỗi **chi theo ngày** của chính user khi request, kèm các baseline; chọn phương pháp bằng backtest có số liệu (`scripts/evaluate_burn_rate.py`). Bài học phụ đã kiểm chứng: fit trên chuỗi lũy kế thì Huber mất tác dụng kháng nhiễu (slope 121.995 so với đáp án 50.000).
- **Test**: `test_single_spike_huber_robust` + bảng MAE trong tài liệu.

### CS07 — Masking: nhiều khoản bất thường che nhau
- **Vì sao sai**: mean/std bị chính ngoại lai kéo lên. Đã kiểm chứng: 14 khoản 35–48k cùng 3 khoản 0,9–1 triệu cho z cổ điển chỉ 2,01 / 2,16 / 2,30, nên cả 3 lọt qua ngưỡng 2,5. Thêm nữa, với `np.std` (`ddof=0`) thì `|z| ≤ √(n−1)`: n=3 → tối đa 1,41, n=7 → 2,45, nghĩa là mọi nhóm n ≤ 7 **không bao giờ** chạm ngưỡng 2,5. Hệ thống "im lặng" mà không ai biết.
- **Giải pháp**: robust z-score (median/MAD; cùng ví dụ trên cho M = 144,5–161,4) + yêu cầu kích thước nhóm tối thiểu, trả `INSUFFICIENT_DATA` minh bạch.
- **Test**: `test_masking_three_outliers_still_flagged`, `test_small_sample_never_flags`.

### CS08 — MAD = 0 khi giá cơm cố định
- **Bối cảnh**: 15 bữa đều 40.000đ → MAD = 0 → chia cho 0 / mọi khoản khác đều "vô cực".
- **Giải pháp**: luật dự phòng `x > Q3 + 1.5·IQR` **và** `x ≥ 3 × median` **và** `x ≥ min_amount`; ghi warning. Không dùng meanAD vì nó bị ngoại lai kéo lên (đã kiểm chứng: M chỉ đạt 2,88–3,21, bỏ sót).
- **Test**: `test_mad_zero_fallback`.

### CS09 — So sánh khập khiễng giữa các danh mục
- **Bằng chứng seed**: `24520001` có trung vị "Ăn uống" 39.000đ, "Học phí & Giáo trình" 78.500đ, "Mua sắm công nghệ" 96.500đ.
- **Vì sao sai**: so toàn cục → mọi khoản mua sách đều "bất thường" so với tiền cơm.
- **Giải pháp**: nhóm so sánh `(user, category)`, fallback có thứ bậc (§6.1), trường `comparison_group` trong output.
- **Kỹ thuật**: `df.groupby("category_id")["amount"].transform("median")` — vector hóa, không vòng lặp.
- **Test**: `test_cross_category_no_false_positive`.

### CS10 — IsolationForest 1 chiều gắn cờ khoản 5.000đ
- **Bằng chứng**: `predict([[5000]]) = -1`.
- **Giải pháp**: loại khỏi luồng mặc định; chỉ xét đuôi trên; ghi rõ điều kiện để dùng IF (đa đặc trưng, đủ mẫu, có script train).
- **Ý nghĩa vấn đáp**: "Nhóm có thử IF, phát hiện nó không thêm thông tin khi chỉ có 1 đặc trưng, nên chọn phương pháp thống kê giải thích được" — thể hiện tư duy phản biện.

### CS11 — Điểm sức khỏe luôn thấp vì cộng nhầm 60 ngày
- **Bằng chứng**: 17.688.000đ (60 ngày) / 4.500.000đ (1 tháng) = 3,93 → luôn bị trừ tối đa.
- **Giải pháp**: mọi thành phần tính theo tháng của `reference_date`; dùng **tiến độ** (`pace`) thay vì tổng tuyệt đối để công bằng với ngày đầu tháng.
- **Test**: `test_health_score_uses_current_month_only`.

### CS12 — Bấm "Quét" 2 lần sinh 2 cảnh báo
- **Giải pháp**: chỉ xử lý `new_ids`; mỗi alert gắn `transaction_id`; kiểm tra trùng trước khi tạo; toàn bộ trong `@transaction.atomic`.
- **Test**: `test_scan_idempotent`.

### CS13 — Xem trộm dữ liệu người khác (IDOR)
- **Kịch bản tấn công**: `GET /analytics/anomalies/?user_id=<uuid của B>`.
- **Giải pháp**: `user_id` chỉ lấy từ JWT; serializer không nhận `user_id`; repository bắt buộc `user_id` keyword-only.
- **Test**: `test_other_user_data_never_leaks`.

### CS14 — File export: ghi chú biến thành công thức Excel
- **Kịch bản**: ghi chú `=HYPERLINK("http://...","Bấm vào")` → mở Excel thành link độc.
- **Giải pháp**: thêm tiền tố `'` cho ô bắt đầu bằng `= + - @`; tên file ASCII + `filename*` UTF-8.
- **Test**: `test_export_filename_and_injection`.

### CS15 — Engine không test được nếu không có Django
- **Vì sao sai**: `model_registry.py` import `django.conf.settings` → mọi engine kéo theo Django.
- **Giải pháp**: engine nhận `model_provider`/`artifact_dir`/`tz` qua constructor; chỉ Service đọc settings.
- **Kỹ thuật**: `typing.Protocol`, Dependency Injection, test bằng `ast`.
- **Test**: `test_engines_do_not_import_django`.

---

## 9. Thứ Tự Thực Hiện, Nhánh Git & Rủi Ro

### 9.1. Lộ trình

| Bước | Task | Nhánh (`<type>/m5-<slug>`) | Phụ thuộc | Ước lượng |
| :-: | :--- | :--- | :--- | :-: |
| 1 | W4.01: `contracts.py`, `exceptions.py`, `validation.py`, `base_analyzer.py`, test isolation, `analytics_engine_contracts.md` | `feat/m5-engine-base-contract` | W3.05 | 1–1,5 ngày |
| 2 | W4.02: `preprocessing.py`, `BurnRateForecaster`, `scripts/evaluate_burn_rate.py` | `feat/m5-burn-rate-forecaster` | Bước 1 | 1,5–2 ngày |
| 3 | W4.03: `SpendingAnomalyDetector`, `FinancialHealthScorer`, cập nhật `TransactionService` | `feat/m5-anomaly-health-score` | Bước 1, 2 | 2 ngày |
| 4 | W4.04: Repository, `AnalyticsService`, serializers, 6 view, export, Swagger, Postman, `web_views` | `feat/m5-analytics-api` | Bước 2, 3 | 2 ngày |
| 5 | Cập nhật Class Diagram + `analytics_engine_explained.md` + chạy seed demo | `docs/m5-analytics-explained` | Bước 4 | 1 ngày |

Mỗi bước 1 PR; điều kiện merge: `pytest` xanh 100%, không giảm số test cũ (test cũ của engine được viết lại theo API mới, không xóa bỏ hành vi).

### 9.2. Rủi ro & phòng ngừa

| Rủi ro | Phòng ngừa |
| :--- | :--- |
| Đổi chữ ký engine làm vỡ `TransactionService`, `web_views`, test cũ | Đổi caller trong cùng PR; grep `run_inference\|AnomalyDetectionEngine\|BurnRateAnalyzer` trước khi merge |
| Dashboard/Postman dùng route cũ | Giữ alias `deprecated` đến bước 4 |
| Kết quả demo khác nhau mỗi lần chạy | Luôn truyền `reference_date`; seed `--seed 221`; không dùng `date.today()` trong engine |
| SQLite (test) vs PostgreSQL (demo) khác xử lý timezone | Repository trả datetime aware; engine tự `tz_convert`; test chạy với `USE_TZ=True` |
| Ngưỡng tạo quá ít/quá nhiều cờ trên seed | Chạy detector trên 6 SV seed, đối chiếu với nhãn `INTENTIONAL_ANOMALY` (18 khoản) → báo precision/recall trong tài liệu |

---

## 10. Các Quyết Định Cần Nhóm Chốt

| # | Câu hỏi | Khuyến nghị | Lý do |
| :-: | :--- | :--- | :--- |
| D1 | Bỏ `burn_rate_huber.joblib` và fit Huber theo user khi request? | **Có** | Artifact hiện tại là trọng số cố định, không tái lập; fit theo user rẻ và giải thích được |
| D2 | Giữ RF + MLP để ra `risk_level`? | **Bỏ khỏi luồng chính**, `risk_level` lấy từ dải điểm Health Score. Nếu muốn giữ ML: phải có `scripts/train_risk_model.py`, dữ liệu nhãn sinh từ seed, báo cáo accuracy/F1 và `artifact_manifest.json` | Hiện không có script train/đánh giá → không trả lời được câu hỏi vấn đáp |
| D3 | Còn giữ `MLModelRegistry` (Singleton)? | Giữ **chỉ khi** D2 giữ ML hoặc có IF đa biến; nếu không → xóa và ghi lý do | Tiêu chí: "chỉ dùng Singleton nếu có nhu cầu dùng chung thực tế" |
| D4 | Tên lớp chuẩn trên Class Diagram | `BurnRateForecaster`, `SpendingAnomalyDetector`, `FinancialHealthScorer` (xóa các alias `BurnRateAnalyzer`, `BurnRatePredictor`, `AnomalyDetector` sau khi chuyển caller) | 1 khái niệm = 1 tên, tránh lúng túng khi trình bày |
| D5 | Ngưỡng mặc định | `lookback=30`, `min_days=7`, `z=3.5`, `iqr_k=1.5`, `min_amount=100.000đ`, `min_group=8`, trọng số 30/30/20/10/10 | Theo tài liệu thống kê chuẩn + quy tắc 50/30/20; có thể tinh chỉnh sau khi chạy trên seed |

Lưu ý: D1–D3 thay đổi nội dung đã ghi trong `ie221-project-conventions` (mục 3, 4) và `class_diagram_business_walkthrough.md` → cập nhật các tài liệu đó trong bước 5.

---

## 11. Đặc Tả Tài Liệu Bàn Giao Khi Hoàn Thành

### 11.1. `docs/analytics_engine_contracts.md` (đầu ra W4.01)
1. Contract đầu vào chung (bảng §4.1) và quy tắc validate.
2. Với từng engine: tham số constructor, cột input, dataclass output (tên trường, kiểu, đơn vị, có thể `null` không), bảng `status`.
3. Ví dụ JSON thật lấy từ SV `24520001` với `reference_date` cố định.
4. Quy tắc version: tăng MINOR khi đổi ngưỡng, MAJOR khi đổi phương pháp/trường output.

### 11.2. Cập nhật Class Diagram (trang 03 — OOP & Design Patterns)
- `BaseFinancialAnalyzer<TResult>`: `+analyze(records): TResult`, `+export_report(result): dict`, `#preprocess()`, `#has_enough_data()`, `#insufficient_result()`, `#compute()` (abstract, in nghiêng).
- 3 lớp con kế thừa; `AnalysisResult` ◁— `BurnRateResult`, `AnomalyResult`, `HealthScoreResult`; `EngineMeta` (composition ◆).
- `AnalyticsService` - - -> 3 engine, ——> `TransactionRepository`, `WalletRepository`, `BudgetRepository`.
- `FinancialHealthScorer` - - -> `SavingStrategy` (Strategy giữ nguyên); `ReportExportAPIView` - - -> `BaseReportExporter`.
- `MLModelRegistry` theo quyết định D3. Xuất lại PNG/PDF trong `docs/diagrams/`.

### 11.3. `docs/analytics_engine_explained.md` — file giải thích cuối cùng
Cấu trúc bắt buộc:
1. **Tổng quan pipeline** (sơ đồ §3.1) và lý do tách View / Service / Repository / Engine.
2. **Bảng kỹ thuật Python & framework đã dùng** (từ §2, ghi rõ file:dòng thực tế sau khi code).
3. **Burn-Rate**: input → tiền xử lý → 4 phương pháp → **bảng backtest MAE/MAPE thật** → lý do chọn → bảng trường hợp biên → giới hạn (không dự báo được khoản chi bất ngờ trong tương lai, giả định chi tiêu tuyến tính, phụ thuộc người dùng ghi đủ giao dịch).
4. **Anomaly**: nhóm so sánh, công thức robust z/IQR, quy tắc gắn cờ, **bảng đối chiếu với 18 nhãn `INTENTIONAL_ANOMALY`** trong seed (precision/recall), giới hạn (chưa xét thời điểm/tần suất; ít dữ liệu thì không cờ).
5. **Health Score**: bảng thành phần + trọng số + ví dụ tính tay đầy đủ cho 1 SV seed (khớp output API).
6. **15 case study** (§8) kèm output thực tế trước/sau khi sửa.
7. **Bảo mật & tái lập**: phân quyền theo user, version engine, cách tái lập demo (`seed_data --reset --seed 221`, `reference_date`).
8. **Cẩm nang vấn đáp** (≥ 10 câu): "Vì sao không dùng Z-score thường?", "Vì sao bỏ IsolationForest?", "Vì sao fit Huber khi request không vi phạm load-only?", "Singleton để làm gì?", "Nếu user chỉ có 2 giao dịch thì sao?", "Chứng minh engine độc lập HTTP thế nào?", ...

### 11.4. Định nghĩa hoàn thành toàn Module 5
- [ ] Tất cả test cũ + mới xanh; engine test không cần DB (`tests/engines/` chạy không có `@pytest.mark.django_db`).
- [ ] 6 API chạy trên Swagger với tài khoản seed `24520001`, `24520004`.
- [ ] Không còn `Model.objects` trong `views/analytics_views.py`; không còn `import django` trong `engines/`.
- [ ] 3 tài liệu §11.1–§11.3 hoàn thành, Class Diagram khớp code.
- [ ] Kết quả demo tái lập được bằng 1 lệnh seed + `reference_date` cố định.
