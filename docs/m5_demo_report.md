# Báo Cáo Tổng Hợp, Kết Quả Kiểm Thử & Cẩm Nang Demo Module 5 (Analytics Engine)

> **Dùng cho**: Review toàn diện Module 5 (Pha 1 → Pha 5), chạy kiểm thử tự động, thuyết trình demo 8 phút + vấn đáp 8 phút trước giảng viên môn **IE221 — Kỹ thuật lập trình Python (UIT)**.
> **Cam kết trung thực số liệu**: 100% số liệu, bảng đối chiếu, ví dụ tính tay và kết quả kiểm thử trong tài liệu này đều được chạy trực tiếp trên mã nguồn nhánh `docs/m5-analytics-explained` với `--seed 221` và `reference_date = 2026-11-23`.

---

## 1. Tổng Quan Những Gì Đã Hoàn Thành (Pha 1 → Pha 5)

Toàn bộ nâng cấp Module 5 được triển khai tuần tự qua 5 pha trên 5 nhánh Git nối tiếp, giữ nguyên 7 bảng CSDL chuẩn 3NF, không sửa migration cũ và không cài thêm thư viện ngoài `requirements.txt`:

| Pha | Nhánh Git | Hạng mục hoàn thành | Kiểm thử xanh |
| :-: | :--- | :--- | :-: |
| **1 (W4.01)** | `feat/m5-engine-base-contract` | Khung `BaseFinancialAnalyzer(ABC, Generic[TResult])` (Template Method `@final analyze`, stateless), contract bất biến (`EngineMeta`, `AnalysisResult`, `AnalysisStatus`), `validate_transactions` (gom đủ mọi lỗi vào `InvalidEngineInputError`), tách `ModelRegistry` khỏi `django.conf.settings`. | `49` (`21` engine) |
| **2 (W4.02)** | `feat/m5-burn-rate-forecaster` | `preprocessing.py` (chuyển múi giờ VN `tz_convert` trước `normalize`, tách chi cố định theo `RecurringBill`, `reindex` lấp ngày `0đ` tới `reference_date`), `BurnRateForecaster` (4 phương pháp: `mean`, `ewm`, `huber_daily_trend`, `linear`), script backtest 23/7 ngày `scripts/evaluate_burn_rate.py`. | `65` (`37` engine) |
| **3 (W4.03)** | `feat/m5-anomaly-health-score` | `SpendingAnomalyDetector` (Modified Z-Score + IQR theo danh mục, vector hóa bằng `groupby().transform`, luật dự phòng `MAD = 0`, `evaluate_candidate` real-time), `FinancialHealthScorer` (5 thành phần theo tháng + `SavingStrategy`), script đánh giá `scripts/evaluate_anomaly_seed.py`. | `83` (`54` engine) |
| **4 (W4.04)** | `feat/m5-analytics-api` | `AnalyticsService` (6 nghiệp vụ + DI Repository), 6 REST API chuẩn + 3 route alias `deprecated=True`, `CSVReportExporter`/`ExcelReportExporter` (chống CSV/Excel injection + 2 sheet `GiaoDich`/`TongHop`), OpenAPI 3 / Swagger `0` warning, cập nhật Postman, gỡ hết lớp/alias cũ (D4). | **`116`** (**`65`** engine) |
| **5 (Docs)** | `docs/m5-analytics-explained` | Hoàn thiện `analytics_engine_explained.md`, `analytics_engine_contracts.md`, đặc tả cập nhật Class Diagram (`class_diagram_m5_changes.md`), đồng bộ `class_diagram_business_walkthrough.md` + skill conventions + `m5_question_bank.md` + báo cáo demo này. | **`116`** (**`65`** engine) |
| **v2.0 (Scope)** | `docs/scope-contract-no-dl` | Chỉnh hợp đồng (SRS/README/báo cáo): bỏ Deep Learning, `RandomForest`, `IsolationForest`; xóa `MLModelRegistry` + `ModelProvider` + 4 file `artifacts/*.joblib` theo D3 (gỡ 2 test registry). | **`114`** (**`64`** engine) |
| **v2.1 (Pha 6)** | `feat/m5-ml-risk-berka` | Huấn luyện `RandomForestClassifier` trên dữ liệu ngân hàng thật Berka (682 khoản vay, 76 vỡ nợ, chống rò rỉ thời gian); 9 đặc trưng tỷ lệ dùng chung train/serving (`risk_features.py`); kiểm chứng chéo 5×10 ROC-AUC `0,807` (LR `0,741`, luật 1 ngưỡng `0,672`); khôi phục `MLModelRegistry` + `ModelProvider` theo D3; `MLRiskClassifier` + API `GET analytics/ml-risk/` (503 khi thiếu model); model card `ml_risk_berka_model_card.md`; Postman 52 request. | **`174`** (**`85`** engine) |

### Danh sách 6 REST API chuẩn (`/api/v1/`) + 3 Route tương thích ngược

| # | Method & Endpoint chuẩn | Mục đích | Phương thức Service | Tương thích cũ (`deprecated=True`) |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `GET analytics/burn-rate/` | Dự báo tốc độ tiêu tiền biến đổi & ngày cạn ví | `AnalyticsService.forecast_burn_rate` | `analytics/burn-rate-forecast/`, `analytics/cashflow-forecast/` |
| 2 | `GET analytics/anomalies/` | Phát hiện giao dịch bất thường (chỉ đọc, không ghi DB) | `AnalyticsService.detect_anomalies` | `GET analytics/detect-anomalies/` |
| 3 | `POST analytics/anomalies/scan/` | Quét & gắn cờ `is_anomaly` + tạo `BudgetAlertLog` idempotent | `AnalyticsService.scan_anomalies` | `POST analytics/detect-anomalies/` |
| 4 | `GET analytics/financial-health/` | Chấm điểm Sức khỏe Tài chính (0–100) + `SavingStrategy` | `AnalyticsService.financial_health` | — |
| 5 | `GET analytics/spending-structure/` | Cơ cấu Thiết yếu vs Không thiết yếu (`groupby`/`pivot_table`, 0 gọi ML) | `AnalyticsService.spending_structure` | — |
| 6 | `GET analytics/export/` | Xuất báo cáo `.csv` (UTF-8 BOM) hoặc `.xlsx` (2 sheet) chống injection | `AnalyticsService.build_export` | — |

---

## 2. Điểm Nhấn Thiết Kế ("Chức Năng Tâm Đắc" Khi Bảo Vệ)

Khi trình bày với giảng viên, đây là **5 điểm sáng kỹ thuật** chứng minh code được thiết kế có chủ đích, không dùng pattern hình thức:

### 2.1. Kiến trúc 5 tầng sạch tuyệt đối & Cô lập hoàn toàn Engine (`CS15`)
- **Ranh giới rõ ràng**: `View` ([analytics_views.py](../apps/finance/views/analytics_views.py)) có **0** lần gọi `Model.objects` — chỉ làm nhiệm vụ HTTP, kiểm tra JWT qua `IsStudentOwner`, parse query qua Serializer và đẩy sang `AnalyticsService` ([analytics_service.py](../apps/finance/services/analytics_service.py)).
- **Engine 100% Python thuần**: Toàn bộ thư mục [apps/finance/engines/](../apps/finance/engines/__init__.py) **không import `django` hay `rest_framework`**, được kiểm chứng tự động bằng phân tích cây cú pháp trừu tượng `ast.parse` trong [`test_engines_do_not_import_django`](../tests/engines/test_engine_isolation.py#L17). Nhờ vậy 64 unit test của Engine chạy chỉ mất ~2,5 giây không cần DB.
- **Tối ưu truy vấn (chống N+1)**: `GET /api/v1/analytics/burn-rate/` kèm xác thực JWT thực thi tối đa **5 câu SQL** (`1` JWT user lookup + `4` truy vấn Repository dùng `.select_related(...).values(...)`).

### 2.2. OOP & Design Patterns thực chất (Không "pattern cho có")
- **Abstraction + Template Method (`BaseFinancialAnalyzer<TResult>`)**: Phương thức `@final analyze()` ([base_analyzer.py:87](../apps/finance/engines/base_analyzer.py#L87)) khóa cứng thứ tự `validate_transactions → preprocess → has_enough_data → insufficient_result / compute`. Lớp con không thể "quên" validate hay quên trường hợp thiếu dữ liệu (sửa triệt để lỗi 1 giao dịch đã dự báo ngày cạn ví ở CS01).
- **Encapsulation + Immutable Contract**: Mọi kết quả (`BurnRateResult`, `AnomalyResult`, `HealthScoreResult`) dùng `@dataclass(frozen=True, slots=True)` và bọc `dict` tham số trong `MappingProxyType` ([contracts.py:114](../apps/finance/engines/contracts.py#L114)), giúp View không thể sửa nhầm kết quả.
- **Strategy Pattern kép**: `SavingStrategy` chọn chiến lược chi tiêu (`BalancedEarlyMonthStrategy` vs `EmergencyEndOfMonthStrategy` siết `0.75x`) theo `risk_level`; `BaseReportExporter` chọn định dạng `.csv` hoặc `.xlsx` qua tham số query mà vẫn giữ chung hàm `generate()` (mở rộng thêm PDF chỉ cần thêm lớp con — Open/Closed Principle).
- **Từ chối giữ pattern hình thức**: Chủ động gỡ `RF/MLP` chưa có dữ liệu huấn luyện thật (D2), gỡ `IsolationForest` 1 chiều (D2/CS10) và gỡ `MLModelRegistry` khỏi 3 Engine thống kê (D3). Registry chỉ quay lại ở v2.1 khi đã có mô hình RandomForest train trên dữ liệu thật Berka, kèm script huấn luyện và manifest sha256.

### 2.3. Tư duy định lượng & Sửa bẫy thực tế (15 Case Study)
- **Tháng/Ngày theo giờ Việt Nam (`Asia/Ho_Chi_Minh`)**: Bữa sáng 06:30 sáng giờ VN (`23:30 UTC` hôm trước) được `tz_convert` trước `normalize` (CS05); chuỗi ngày được `reindex(..., fill_value=0)` tới `reference_date` để ngày về quê không tiêu không bị "biến mất" (CS02).
- **Fit `HuberRegressor` trên chuỗi ngày thay vì chuỗi lũy kế (CS06)**: Trên chuỗi lũy kế, một ngày chi đột biến 1.500.000đ tạo thành bậc thang kéo Huber lên `121.995đ`; fit trên chuỗi ngày giữ nguyên mức chi nền `50.000đ` và thắng MAE ở **4/6 sinh viên** trong backtest 23/7 ngày.
- **Modified Z-Score + IQR theo nhóm danh mục chống Masking (CS07–CS09)**: Z-score cổ điển (`ddof=0`) luôn bị chặn trên ở $\sqrt{n-1}$ (nhóm $n \le 7$ không bao giờ chạm ngưỡng `2,5`) và bị chính 3 khoản outlier kéo lên để lọt hết (`z = 2.01–2.30`). Modified Z-Score (`median/MAD`, `M >= 3.5`) kết hợp rào trên `IQR` và ngưỡng sàn `100.000đ` bắt trọn 3 outlier (mặc dù kèm luật dự phòng khi `MAD = 0` như ăn cơm cùng giá 40.000đ mỗi ngày).

### 2.4. Phòng thủ bảo mật & Toàn vẹn dữ liệu thực chiến
- **Chống IDOR 3 tầng (CS13)**: (1) Serializer không khai báo trường `user_id`; (2) View chỉ lấy `user_id=request.user.id` từ JWT; (3) Mọi hàm Repository đều ép tham số `*, user_id` keyword-only (gọi thiếu ném `TypeError`). Kể cả attacker gửi `?user_id=<UUID của B>` lên 6 API hay export CSV đều nhận đúng dữ liệu của chính mình.
- **Chống CSV/Excel Formula Injection (CS14)**: Mọi ô văn bản đi qua [`sanitize_spreadsheet_cell()`](../apps/finance/engines/exporters.py#L26) để chèn tiền tố `'` trước `=`, `+`, `-`, `@`, `\t`, `\r` (vô hiệu hóa `=HYPERLINK(...)`); Excel xuất đủ 2 sheet `GiaoDich` + `TongHop`; tên file dùng ASCII an toàn kết hợp `filename*=UTF-8''...` chuẩn RFC 5987.
- **Idempotent Scan trong `@transaction.atomic` (CS12)**: `AnalyticsService.scan_anomalies()` chỉ cập nhật `new_ids` chưa từng gắn cờ (qua `bulk_update` + tự gán `updated_at`) và gọi `create_anomaly_alert_if_absent()`, nên bấm quét 2 lần liên tiếp không bao giờ tạo cảnh báo trùng.

---

## 3. Danh Mục Đầy Đủ 116 Tests & Kết Quả Chạy Thật

### 3.1. Bảng phân bố 116 tests theo từng module

| Nhóm kiểm thử | File test | Số test | Phụ thuộc DB? | Nội dung kiểm chứng chính |
| :--- | :--- | :-: | :-: | :--- |
| **Engines thuần Python** | [`tests/engines/test_anomaly_detector.py`](../tests/engines/test_anomaly_detector.py) | **12** | Không | Dữ liệu bình thường, masking 3 outlier, cross-category, nhóm `< 8` mẫu, `MAD=0`, chi cố định, dưới 100k, bất biến khi đảo thứ tự |
| **Engines thuần Python** | [`tests/engines/test_base_analyzer.py`](../tests/engines/test_base_analyzer.py) | **6** | Không | Chặn khởi tạo `ABC`, lớp con thiếu `compute`, thứ tự Template Method, input rỗng `[]`, đóng băng `MappingProxyType`, từ chối `datetime` ở `reference_date` |
| **Engines thuần Python** | [`tests/engines/test_burn_rate.py`](../tests/engines/test_burn_rate.py) | **16** | Không | Chi đều (`2026-11-30`), ngày 0đ xen kẽ, chuỗi ngày nghỉ cuối kỳ, tách KTX + hóa đơn chờ, Huber kháng spike, 6 ca biên (`INSUFFICIENT_DATA`, `ZERO_BURN`, `beyond_horizon`...), múi giờ VN, tính tái lập, từ chối `float` ở constructor |
| **Engines thuần Python** | [`tests/engines/test_engine_isolation.py`](../tests/engines/test_engine_isolation.py) | **1** | Không | Quét AST toàn bộ `engines/*.py` (0 import `django`/`rest_framework`) |
| **Engines thuần Python** | [`tests/engines/test_exporters.py`](../tests/engines/test_exporters.py) | **11** | Không | `sanitize_spreadsheet_cell` với `= + - @ \t \r`, CSV BOM `utf-8-sig`, Excel 2 sheet `GiaoDich` & `TongHop` |
| **Engines thuần Python** | [`tests/engines/test_health_score.py`](../tests/engines/test_health_score.py) | **5** | Không | Khớp ví dụ tính tay 5 thành phần (73đ → `WARNING`), chỉ lọc tháng hiện tại, 3 dải `SAFE`/`WARNING`/`HIGH_RISK_BROKE` |
| **Engines thuần Python** | [`tests/engines/test_validation.py`](../tests/engines/test_validation.py) | **13** | Không | 11 ca input hỏng (NaN, Inf, âm, bool, ngày sai, trùng ID), gom đủ mọi lỗi trên nhiều dòng, naive datetime + warning VN |
| **API & Tích hợp M5** | [`tests/test_analytics_api.py`](../tests/test_analytics_api.py) | **16** | Có | API khớp 100% Service, lọc `start_date..end_date`, 7 ca HTTP 400 `validation_error`, chống IDOR 6 endpoint (`?user_id=<B>`), HTTP 401 khi thiếu token, `spending-structure` 0 gọi ML, `<= 5` SQL query trên `burn-rate`, export injection + RFC 5987, OpenAPI schema 0 warning, smoke test JWT thật `24520001` & `24520004` + `/dashboard/` |
| **Service & Repo M5** | [`tests/test_analytics_service.py`](../tests/test_analytics_service.py) | **6** | Có | Ép `*, user_id` keyword-only (`TypeError`), DI stub repos, `spending_structure` rỗng & `groupby`/`pivot_table`, dịch `InvalidEngineInputError` → `DomainValidationException`, `build_export` lọc khoảng ngày + chống injection |
| **Engine E2E & Scan** | [`tests/test_analytics_engine.py`](../tests/test_analytics_engine.py) | **5** | Có | `burn-rate` endpoint, `SpendingAnomalyDetector`, `scan_anomalies` idempotent trên cả legacy + canonical route, `financial-health`, `export` |
| **Nền tảng & Module 1–4** | `test_auth.py` (6), `test_core.py` (4), `test_seed_data.py` (4), `test_transactions.py` (5), `test_wallet_transfer.py` (4) | **23** | Có | Auth/JWT/RBAC, `BaseModel`/`BaseRepository`/`APIResponse`, seed 7 bảng idempotent, ghi giao dịch real-time + hoàn tiền soft delete + hóa đơn KTX, chuyển ví `@transaction.atomic` |
| **Tổng cộng** | **15 file test** | **114** | **64 + 50** | **100% XANH (tăng từ 28 test ban đầu lên 114 test; toàn repo sau khi gộp M1/M4 là 144 test)** |

### 3.2. Kết quả chạy thực tế mới nhất (Ghi nhận trực tiếp từ terminal)

```text
> .\.venv\Scripts\python.exe manage.py check
System check identified no issues (0 silenced).

> .\.venv\Scripts\python.exe -X utf8 manage.py spectacular --validate --fail-on-warn --file NUL
(exit code 0 — 0 errors, 0 warnings)

> .\.venv\Scripts\python.exe -m pytest tests/engines -v
============================= 64 passed in 2.43s ==============================

> .\.venv\Scripts\python.exe -m pytest tests -q
============================ 116 passed in 46.89s =============================
```

### 3.3. Kết quả đánh giá định lượng & Output mẫu (`seed=221`, `reference_date=2026-11-23`)
1. **Backtest Burn-Rate 23/7 ngày** (`.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_burn_rate.py --seed 221`):
   - `huber_daily_trend` thắng MAE ở **4/6 sinh viên**; MAE trung bình: **`282,184đ/ngày`** (tốt hơn `ewm_baseline` `282,438đ`, `linear_daily_trend` `287,108đ`, `mean_baseline` `291,895đ`).
2. **Độ chính xác phát hiện bất thường trên 18 nhãn `INTENTIONAL_ANOMALY`** (`.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_anomaly_seed.py`):
   - Trên `998` giao dịch `EXPENSE` (`861` khoản biến đổi xét sau khi tách `is_fixed`): **`TP = 18`, `FP = 2`, `FN = 0`** → **Precision = `0.9000`**, **Recall = `1.0000`**, **F1 = `0.9474`**.
3. **Cặp sinh viên đối chiếu khi demo (`reference_date=2026-11-23`)**:

| Chỉ số | SV `24520001` — Trương Huy Hoàng *(Ổn định, đủ 5 thành phần)* | SV `24520004` — Phạm Ngọc Hân *(Sắp cạn ví, thiếu thu nhập MTD)* |
| :--- | :--- | :--- |
| **Số dư khả dụng** | `4,000,000đ` (`pending=0đ`) | `980,000đ` (`pending=0đ`) |
| **Burn-Rate (`huber_daily_trend`)** | `104,829đ/ngày` (so với `mean 235,233đ`) | `170,560đ/ngày` (so với `mean 243,167đ`) |
| **Ngày dự kiến cạn ví** | `2026-12-31` (còn **`38 ngày`**, `is_critical=false`) | **`2026-11-28`** (chỉ còn **`5 ngày`** < 8 ngày còn lại, `is_critical=true`) |
| **Hạn mức an toàn/ngày** | `500,000đ/ngày` (`cap = 375,000đ` theo Strategy) | `122,500đ/ngày` (`cap = 91,875đ` theo Strategy) |
| **Anomaly phát hiện** | `3` / `146` khoản biến đổi (`1,280k`, `1,050k`, `1,650k`) | `3` / `126` khoản biến đổi (`1,280k`, `1,050k`, `1,650k`) |
| **Điểm Sức khỏe Tài chính** | **`57/100` (`WARNING`)** — dùng đủ 5 thành phần (`0.3/0.3/0.2/0.1/0.1`) | **`51/100` (`WARNING`)** — thiếu `cashflow`, tự chuẩn hóa 4 thành phần (`0.3333/0.3333/0.2222/0.1111`) |
| **Cơ cấu chi tiêu (30 ngày)** | `8,956,000đ` (`63.0%` thiết yếu / `37.0%` không thiết yếu, 99 GD) | `8,982,000đ` (`53.6%` thiết yếu / `46.4%` không thiết yếu, 81 GD) |

---

## 4. Hướng Dẫn Cách Chạy Test & Kịch Bản Demo Trực Tiếp (8 + 8 Phút)

### 4.1. Bộ lệnh kiểm tra trước khi lên bảng

```powershell
# Bước 1: Kích hoạt môi trường & kiểm tra sức khỏe Django + OpenAPI Schema
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe -X utf8 manage.py spectacular --validate --fail-on-warn --file NUL

# Bước 2: Chạy riêng 65 unit test Engine thuần Python (không cần DB — chứng minh Engine cô lập HTTP/Django)
.\.venv\Scripts\python.exe -m pytest tests/engines -v

# Bước 3: Chạy riêng bộ test API Module 5 (IDOR, query count <= 5, Export injection, Swagger, 24520001/24520004)
.\.venv\Scripts\python.exe -m pytest tests/test_analytics_api.py tests/test_analytics_service.py -v

# Bước 4: Chạy toàn bộ 116 tests toàn dự án
.\.venv\Scripts\python.exe -m pytest tests -q

# Bước 5: Chạy lại 2 script đánh giá định lượng (tái lập 100%)
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_burn_rate.py --seed 221
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_anomaly_seed.py

# Bước 6: Nạp lại DB demo chuẩn trước khi mở Server
.\.venv\Scripts\python.exe manage.py seed_data --reset --seed 221
.\.venv\Scripts\python.exe manage.py runserver
```

### 4.2. Tài khoản mẫu Demo (Khóa 2024 UIT — `seed=221`)

| Vai trò | Email đăng nhập | Mật khẩu mặc định | Ghi chú sử dụng khi demo |
| :--- | :--- | :--- | :--- |
| **Student 1 (Ổn định)** | `24520001@gm.uit.edu.vn` | `Student@123` *(hoặc `SEED_DEMO_STUDENT_PASSWORD`)* | Đủ 200 giao dịch, đủ 5 thành phần Health Score (57đ) |
| **Student 2 (Nguy cơ cạn ví)** | `24520004@gm.uit.edu.vn` | `Student@123` | Cảnh báo cạn ví `2026-11-28` (`is_burn_rate_critical=true`), minh họa tự chuẩn hóa trọng số |
| **Admin** | `admin@uit.edu.vn` | `Admin@123` *(hoặc `SEED_DEMO_ADMIN_PASSWORD`)* | Tài khoản quản trị viên |

### 4.3. Kịch bản Demo 8 phút gợi ý (Thao tác mượt, trúng điểm chấm)

1. **Phút 1 — Chạy nhanh Engine tests & Kiến trúc (trên VS Code / Terminal Light Mode)**:
   - Chạy `pytest tests/engines -v` (~2,5s ra **64 passed**) để chứng minh toàn bộ logic toán học chạy thuần Python không phụ thuộc Django/DB (`test_engine_isolation.py` xác minh bằng AST).
2. **Phút 2 — Mở Web Dashboard Hybrid MVT**:
   - Truy cập `http://127.0.0.1:8000/dashboard/?student=24520001&reference_date=2026-11-23` và đổi `?student=24520004` để thầy thấy cùng 1 `AnalyticsService` phục vụ cả HTML Template lẫn REST API.
3. **Phút 3–4 — Đăng nhập JWT & Chạy 6 API trên Swagger UI** (`http://127.0.0.1:8000/api/schema/swagger/`):
   - Gọi `POST /api/v1/auth/login/` lấy `access` token của `24520001@gm.uit.edu.vn`, nhấn **Authorize** (`Bearer <token>`).
   - Gọi `GET /api/v1/analytics/burn-rate/?reference_date=2026-11-23` → chỉ ra `huber_daily_trend` (`104.829đ/ngày`) kháng nhiễu so với `mean_baseline` (`235.233đ/ngày`), tách `1.899.000đ` chi cố định.
   - Gọi `GET /api/v1/analytics/financial-health/?reference_date=2026-11-23` → chỉ ra 5 thành phần breakdown cộng ra đúng `57/100` và khuyến nghị từ `EmergencyEndOfMonthStrategy`.
   - Gọi `GET /api/v1/analytics/spending-structure/?reference_date=2026-11-23` → chỉ ra `pandas_groupby_pivot` theo danh mục và theo tuần.
4. **Phút 5–6 — 3 Màn biểu diễn kỹ thuật "ăn điểm"**:
   - **Idempotent Scan**: Bấm `POST /api/v1/analytics/anomalies/scan/` **2 lần liên tiếp**. Lần 2 trả `newly_flagged: []`, mở `GET /api/v1/alerts/` chứng minh không sinh cảnh báo trùng.
   - **Chống IDOR**: Trên Swagger, thêm tay tham số trên URL `/api/v1/analytics/anomalies/?user_id=<UUID của 24520004>` khi đang dùng token của `24520001` → kết quả vẫn chỉ trả giao dịch của `24520001` (`test_other_user_data_never_leaks`).
   - **Chống CSV/Excel Injection & Xuất 2 Sheet**: Tạo 1 giao dịch chi có `note = =HYPERLINK("http://evil.example","Click")` rồi gọi `GET /api/v1/analytics/export/?export_format=xlsx` → mở file tải về cho thấy 2 sheet `GiaoDich` / `TongHop` và ô ghi chú đã có dấu `'` ở đầu (`'=HYPERLINK(...)`).
5. **Phút 7–8 — Tổng kết Thực nghiệm & Chốt câu hỏi vấn đáp**:
   - Mở nhanh bảng backtest `evaluate_burn_rate.py` (thắng 4/6 SV) và `evaluate_anomaly_seed.py` (`Precision 0.90 / Recall 1.00`) để chốt tính trung thực khoa học.

---

## 5. Bản Đồ Tài Liệu Tham Chiếu Nhanh Khi Vấn Đáp

- **Công thức, case study CS01–CS15 & 12 câu vấn đáp trọng tâm**: [`docs/analytics_engine_explained.md`](analytics_engine_explained.md)
- **90 câu hỏi hiểu sâu + bài tập PRIMM + dẫn chứng `file:dòng`**: [`docs/m5_question_bank.md`](m5_question_bank.md)
- **Contract input/output & quy tắc versioning**: [`docs/analytics_engine_contracts.md`](analytics_engine_contracts.md)
- **Cập nhật sơ đồ lớp Trang 03 (Mermaid + hướng dẫn Draw.io)**: [`docs/class_diagram_m5_changes.md`](class_diagram_m5_changes.md) và [`docs/class_diagram_business_walkthrough.md`](class_diagram_business_walkthrough.md)
