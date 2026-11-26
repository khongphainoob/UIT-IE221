# Handoff cho Gemini — Module 5 Analytics Engine (W4.01 → W4.04)

> **Người nhận**: Gemini (agent code chạy trong repo này).
> **Người hưởng kết quả**: nhóm sinh viên IE221, những người sẽ **trình bày và bị vấn đáp** về từng dòng code. Code chạy được nhưng nhóm không giải thích được thì coi như **chưa xong**.
> **Tài liệu đi kèm**:
> - [analytics_engine_plan_w4.md](analytics_engine_plan_w4.md) — plan kỹ thuật chi tiết (phần "cái gì" và "vì sao").
> - [m5_question_bank.md](m5_question_bank.md) — bộ câu hỏi kiểm tra mức hiểu. Bạn phải cập nhật đáp án theo code thật sau mỗi pha.
> **Ngày bàn giao**: 26/11/2026.

---

## 0. Prompt khởi động (dán nguyên văn vào Gemini)

```text
Bạn là kỹ sư Python/Django tham gia đồ án IE221 (UIT). Hãy đọc kỹ file
docs/handoff_gemini_m5_analytics.md rồi làm theo đúng thứ tự các pha ở mục 7.

Yêu cầu cố định:
1. Làm từng pha một. Hết mỗi pha, DỪNG LẠI và báo cáo theo mẫu ở mục 9, chờ tôi duyệt rồi mới làm pha sau.
2. Tuân thủ toàn bộ "Luật cứng" ở mục 2. Gặp tình huống ở mục "Dừng & hỏi" thì hỏi tôi, không tự quyết.
3. Mọi con số đưa vào tài liệu phải đến từ việc CHẠY code thật (dán lệnh và output). Không được bịa hay ước lượng.
4. Viết docstring và tài liệu giải thích theo chuẩn ở mục 8, bằng tiếng Việt, để sinh viên năm 2 đọc hiểu được.
5. Sau mỗi pha, cập nhật phần "Đáp án" trong docs/m5_question_bank.md cho khớp với code vừa viết (dẫn file:dòng).
Bắt đầu với Pha 1.
```

---

## 1. Mục tiêu và tiêu chí nghiệm thu

Xây lại lõi Module 5 (Analytics Engine) của backend Django theo 4 task:

| Task | Đầu ra | Tiêu chí nghiệm thu (của giảng viên) |
| :-- | :-- | :-- |
| **W4.01** | `base_analyzer.py`, contract dữ liệu, registry (nếu cần), tài liệu contract | Engine độc lập với tầng HTTP; interface rõ; không dùng pattern "cho có" mà không giải thích được lý do |
| **W4.02** | `burn_rate_engine.py`, dự báo tái lập được | Kết quả có ý nghĩa; không trả ngày dự báo vô lý khi thiếu dữ liệu; giải thích được input, phương pháp, giới hạn |
| **W4.03** | `anomaly_engine.py`, logic health score, tài liệu thuật toán | Có test chứng minh hành vi; giải thích được vì sao giao dịch bị gắn cờ và điểm được tính thế nào |
| **W4.04** | 6 Analytics API trên Swagger | Gọi được trên Swagger; response đúng schema; kết quả khớp service test; chỉ trả dữ liệu của chính người dùng |

---

## 2. Luật cứng (vi phạm là phải làm lại)

1. **Kiến trúc 5 tầng**: `View → Serializer → Service → Repository → Model`, và `Service → Engine`. **Cấm** gọi `Model.objects` trong `views/`.
2. **Engine là Python thuần**: không file nào trong `apps/finance/engines/` được `import django` hay `rest_framework`, kể cả gián tiếp. Có test bằng `ast` để chứng minh (Pha 1).
3. **Không gọi `date.today()` / `timezone.now()` trong engine**: `reference_date` và `tz` phải truyền vào qua constructor, để kết quả tái lập được.
4. **Tiền**: Repository và Service dùng `Decimal`. Engine được chuyển sang `float` để tính toán, nhưng tiền ở đầu ra phải làm tròn tới đồng (VNĐ không có xu). Cấm cộng trừ số dư ví bằng `float`.
5. **Không thêm bảng CSDL** (giữ đúng 7 bảng 3NF), không sửa migration cũ. Cần thêm cột thì dừng lại hỏi.
6. **Không thêm thư viện vào `requirements.txt`**. Thư viện chỉ dùng cho nghiên cứu offline (Pha 6) thì để trong `requirements-research.txt` riêng.
7. **Không xóa test cũ mà không có test thay thế** kiểm tra cùng hành vi. Số test chỉ được tăng.
8. **Không bịa số liệu**: bảng backtest, precision/recall, ví dụ JSON đều phải dán từ output chạy thật.
9. **Git**:
   - `main` hiện chỉ có commit khởi tạo; toàn bộ code mới nhất nằm ở nhánh `feat/m0-seed-data-2452-dataset`. Tạo nhánh pha từ nhánh đó (hoặc từ `main` nếu nhóm báo đã merge).
   - Tên nhánh: `feat/m5-<slug>` (xem mục 7). Commit theo kiểu repo: `feat(m5-engine): ...`, `test(m5-engine): ...`, `docs(m5): ...`.
   - **Không push lên `main`, không force-push, không merge PR.**
10. **Không commit dữ liệu tải ngoài** (`data/external/`) hay file bí mật (`.env`).
11. **Giữ tương thích trong lúc chuyển đổi**: route cũ (`burn-rate-forecast`, `cashflow-forecast`, `detect-anomalies`) giữ lại làm alias, đánh dấu `deprecated=True` trên Swagger, vì Postman và dashboard đang dùng.

---

## 3. Môi trường và lệnh (Windows, PowerShell)

```powershell
# Kích hoạt môi trường ảo và kiểm tra sức khỏe trước khi code
.\.venv\Scripts\Activate.ps1
python manage.py check
python -m pytest -q                      # hiện tại: 28 passed

# Chạy riêng test engine (không cần DB)
python -m pytest tests/engines -q

# In tiếng Việt ra console Windows mà không lỗi encoding
python -X utf8 scripts/evaluate_burn_rate.py

# Dữ liệu demo tái lập (6 SV 2452xxxx, 1.025 giao dịch)
python manage.py seed_data --reset --seed 221

# Swagger
python manage.py runserver
#   http://127.0.0.1:8000/api/schema/swagger/   (UI)
#   http://127.0.0.1:8000/api/schema/           (OpenAPI JSON/YAML)
```

Lưu ý môi trường:
- `pytest.ini` có `--nomigrations`: DB test tạo bảng thẳng từ model, nhưng **vẫn cần** `@pytest.mark.django_db` cho test chạm DB.
- `settings.TIME_ZONE = "Asia/Ho_Chi_Minh"`, `USE_TZ = True`. Datetime lấy từ ORM là datetime **aware**.
- Console Windows dùng cp1252: in chữ có dấu thì phải chạy với `-X utf8`.

---

## 4. Đọc trước theo thứ tự (bắt buộc)

1. `.agents/skills/ie221-project-conventions/SKILL.md` — quy ước kiến trúc và các điều cấm.
2. `.agents/skills/ie221-feature-workflow-git-testing/SKILL.md` — quy trình Git/test, Definition of Done.
3. [analytics_engine_plan_w4.md](analytics_engine_plan_w4.md): §1 (lỗi đã kiểm chứng), §3 (kiến trúc đích), §4–§7 (spec từng task), §8 (case study).
4. Code hiện tại: `apps/finance/engines/*.py`, `apps/finance/views/analytics_views.py`, `apps/finance/views/web_views.py`, `apps/finance/repositories/*.py`, `apps/finance/services/transaction_service.py`, `core/responses.py`, `core/exceptions.py`, `tests/test_analytics_engine.py`, `tests/conftest.py`.
5. [seed_data_guide.md](seed_data_guide.md) — 6 hồ sơ sinh viên và các `scenario_tag` (`INTENTIONAL_ANOMALY`, `FIXED_KTX_BILL`, `EDGE_MIN_AMOUNT`).

---

## 5. Sự thật đã kiểm chứng (dùng làm căn cứ, không cần đo lại)

Các số dưới đây đã được đo bằng cách chạy code thật ngày 23–26/11/2026.

| # | Sự thật | Hệ quả cho việc thiết kế |
| :-: | :-- | :-- |
| F1 | `artifacts/burn_rate_huber.joblib` có `coef_ = [0.45, 0.55]`, `intercept_ = 0`; không có script train | Đây là trọng số viết tay. Bỏ nó, thay bằng ước lượng trên dữ liệu của chính user |
| F2 | `anomaly_iforest.joblib` chỉ có 1 đặc trưng, `contamination=0.05`; `predict([[5000]]) = -1` | IsolationForest không thêm thông tin so với IQR. Bỏ khỏi luồng mặc định |
| F3 | SV `24520001` chi 17.688.000đ trong 60 ngày, hạn mức tháng 4.500.000đ → tỷ lệ 3,93 | Health score cũ sai vì cộng toàn bộ lịch sử. Phải tính theo tháng |
| F4 | Engine chia ngày theo UTC; app chạy giờ VN | Giao dịch 06:30 ngày 05/11 giờ VN (tức 23:30 UTC ngày 04/11) bị tính sang ngày 04/11 |
| F5 | `np.std` mặc định `ddof=0` → z tối đa của một nhóm n phần tử là `√(n−1)` | n=3 → 1,41; n=7 → 2,45: ngưỡng 2,5 không bao giờ kích hoạt khi n ≤ 7 |
| F6 | 30 ngày × 50.000đ, ngày thứ 16 thêm 1.500.000đ: Huber trên **lũy kế** → 121.995; linear lũy kế → 125.083; Huber trên **chuỗi ngày** → 50.000; linear chuỗi ngày → 104.839; mean → 100.000 | Fit Huber trên chuỗi chi **theo ngày**, không fit trên chuỗi lũy kế |
| F7 | Chi cách ngày (50.000đ / 0đ): Huber chuỗi ngày → 22.583; mean → 25.000 | Huber ước lượng thấp khoảng 10% với kiểu chi này. Ghi vào phần giới hạn, để backtest quyết định |
| F8 | 14 khoản 35.000–48.000đ + 900k/950k/1.000k: z cổ điển 2,01/2,16/2,30; robust M 144,5/152,9/161,4; rào IQR 59.000 | Có hiện tượng masking. Dùng robust z (median/MAD) |
| F9 | 10×40k + 42k/38k/41k/39k + 900k/950k/1.000k: MAD = 0; nếu thay bằng meanAD thì M chỉ được 2,88/3,04/3,21 | Khi MAD = 0 thì không dùng meanAD. Dùng luật: rào IQR **và** ≥ 3 × median **và** ≥ `min_amount` |
| F10 | Seed: 998 giao dịch EXPENSE, 18 `INTENTIONAL_ANOMALY`, 12 `FIXED_KTX_BILL` (450.000đ/tháng/SV) | Dùng làm nhãn để đo precision/recall và kiểm tra việc tách khoản cố định |
| F11 | Postman dùng `analytics/burn-rate-forecast/` và `analytics/detect-anomalies/`; dashboard (`web_views.py`) tự khởi tạo engine | Phải chuyển `web_views` sang `AnalyticsService`; giữ alias route |

---

## 6. Quyết định đã chốt mặc định

Nếu thấy có lý do mạnh để đổi một quyết định dưới đây, **dừng lại và hỏi**, không tự đổi.

| # | Quyết định | Lý do ngắn |
| :-: | :-- | :-- |
| D1 | Bỏ `burn_rate_huber.joblib`. Burn rate = Huber trên chuỗi chi **theo ngày** của user (fit khi có request) + các baseline để so sánh | F1, F6 |
| D2 | `risk_level` lấy từ **dải điểm Health Score** (≥75 SAFE, 50–74 WARNING, <50 HIGH_RISK_BROKE). RF/MLP cũ bị gỡ khỏi luồng chính | Không có script train, không có số liệu đánh giá → không giải thích được |
| D3 | `MLModelRegistry` (Singleton): **chỉ giữ nếu Pha 6 tạo ra artifact thật** (RF train trên Berka). Nếu không có Pha 6 thì xóa registry và ghi lý do vào tài liệu | Tiêu chí W4.01: chỉ dùng Singleton khi có nhu cầu dùng chung thực tế |
| D4 | Tên lớp chuẩn: `BurnRateForecaster`, `SpendingAnomalyDetector`, `FinancialHealthScorer`. Alias cũ chỉ giữ trong lúc chuyển caller, đến Pha 4 thì xóa | Một khái niệm chỉ có một tên |
| D5 | Ngưỡng mặc định: `lookback_days=30`, `min_days_observed=7`, `min_active_days=3`, `z_threshold=3.5`, `iqr_k=1.5`, `min_amount=100_000`, `min_group_size=8`, `median_multiple=3`; trọng số health 30/30/20/10/10 | Theo chuẩn thống kê (Iglewicz–Hoaglin, Tukey) và quy tắc 50/30/20 |
| D6 | Dữ liệu thật (Pha 6, tùy chọn): Berka (thật, ẩn danh) để train risk + backtest burn rate; IBM Credit Card (mô phỏng, có nhãn fraud) để đánh giá anomaly; Chronos-Bolt chỉ làm mốc so sánh offline | Kết quả khảo sát dữ liệu ngày 23/11 |

---

## 7. Kế hoạch theo pha

Mỗi pha = 1 nhánh = 1 PR. Hết mỗi pha phải: `pytest` xanh 100%, báo cáo theo mục 9, chờ duyệt.

### Pha 1 — W4.01: Khung `BaseFinancialAnalyzer` và contract

- **Nhánh**: `feat/m5-engine-base-contract`
- **Đọc**: plan §4.
- **Làm**:
  1. `engines/contracts.py`:
     - `AnalysisStatus(str, Enum)` gồm `OK`, `INSUFFICIENT_DATA`, `ZERO_BURN`, `NON_POSITIVE_BALANCE`.
     - `EngineMeta` và `AnalysisResult` là `@dataclass(frozen=True, slots=True)`, có `to_dict()` (đổi `date` sang chuỗi ISO, `Enum` sang `.value`, `Decimal` sang `int`).
  2. `engines/exceptions.py`: `InvalidEngineInputError(ValueError)` có thuộc tính `errors: list[dict]` (mỗi phần tử gồm `row`, `field`, `message`).
  3. `engines/validation.py`: `validate_transactions(records, required_columns, *, tz) -> pd.DataFrame`.
     - **Rỗng** → trả DataFrame rỗng đúng cột (không ném lỗi).
     - **Sai kiểu / `amount ≤ 0` / NaN / ngày sai / `id` trùng** → ném `InvalidEngineInputError` liệt kê đủ các dòng lỗi.
     - **Datetime naive** → coi là giờ VN và thêm warning.
  4. `engines/base_analyzer.py`: `BaseFinancialAnalyzer(ABC, Generic[TResult])` theo mẫu ở plan §4.3:
     - `analyze()` là Template Method, lớp con **không override**.
     - Các hook abstract: `preprocess`, `has_enough_data`, `insufficient_result`, `compute`.
     - `export_report(result) -> dict`.
     - Constructor nhận `reference_date` (bắt buộc, keyword-only) và `tz`.
  5. `engines/model_registry.py`: nhận `artifact_dir: Path` qua constructor, **bỏ** `from django.conf import settings`. Tạm giữ để không vỡ code cũ; số phận cuối cùng quyết định ở D3.
  6. Chưa viết lại các engine con ở pha này. Chỉ cần các engine cũ vẫn chạy được: tạm để chúng kế thừa một lớp `LegacyAnalyzer`, hoặc giữ nguyên import, miễn test cũ xanh.
  7. Viết [analytics_engine_contracts.md](analytics_engine_contracts.md) theo plan §11.1. Phần ví dụ JSON được để `TODO`, điền ở Pha 2–3.
- **Giải thích bắt buộc** (theo mục 8):
  - Docstring lớp `BaseFinancialAnalyzer` trả lời: vì sao dùng ABC, vì sao `analyze()` cố định thứ tự, vì sao engine stateless.
  - Trong `contracts.py`, giải thích vì sao `frozen=True` và vì sao `Enum` kế thừa `str`.
- **Test** (tạo thư mục `tests/engines/`, không dùng DB): đủ 8 test ở plan §4.5. Riêng `test_engines_do_not_import_django` duyệt mọi file `engines/*.py` bằng `ast.walk`, tìm `Import`/`ImportFrom` có tên bắt đầu bằng `django` hoặc `rest_framework`.
- **DoD**: test cũ và mới đều xanh; `ast` test xanh (registry không còn import django); file contract có đủ khung.
- **Dừng và hỏi khi**: cần đổi chữ ký mà làm vỡ `TransactionService` hoặc `web_views` ngay ở pha này.

### Pha 2 — W4.02: `BurnRateForecaster`

- **Nhánh**: `feat/m5-burn-rate-forecaster`
- **Đọc**: plan §5, case study CS01–CS06.
- **Làm**:
  1. `engines/preprocessing.py`:
     - `to_local_daily_series(df, *, tz, start, end, value_col="amount") -> pd.Series`: `tz_convert` → `normalize` → `resample("D").sum()` → `reindex(pd.date_range(start, end, freq="D"), fill_value=0)`.
     - `split_fixed_variable(df, fixed_category_ids)` trả về 2 DataFrame.
  2. `engines/burn_rate_engine.py` — `BurnRateForecaster(BaseFinancialAnalyzer[BurnRateResult])`:
     - Tham số constructor: `reference_date`, `tz`, `current_balance: Decimal`, `pending_fixed_bills: Decimal = 0`, `fixed_category_ids: frozenset = frozenset()`, `lookback_days=30`, `safety_buffer: Decimal = 0`, `min_days_observed=7`, `min_active_days=3`.
     - Tính 4 phương pháp: `mean_baseline`, `ewm_baseline` (span 7), `huber_daily_trend` (mặc định khi ≥ 14 ngày quan sát), `linear_daily_trend` (chỉ để so sánh).
     - Nếu Huber cho kết quả âm hoặc NaN → rơi về `mean_baseline` và thêm warning.
     - Xử lý biên đúng bảng plan §5.5. Ngày cạn vượt quá 365 ngày → trả `null` kèm warning `beyond_horizon`.
     - `assumptions: tuple[str, ...]` là các câu tiếng Việt dùng để hiển thị và giải thích.
  3. Mở rộng `TransactionRepository.get_expense_history(*, user_id, start, end)` (keyword-only, `user_id` bắt buộc) và thêm hàm lấy `fixed_category_ids`, `pending_fixed_bills` từ `RecurringBill` (đặt ở `BudgetRepository`).
  4. `scripts/evaluate_burn_rate.py`:
     - Đọc `data/uit_student_expenses_dataset.csv`; với mỗi SV, dùng 23 ngày làm dữ liệu ước lượng và 7 ngày cuối làm tập kiểm tra.
     - In bảng Markdown MAE/MAPE của 4 phương pháp.
     - Có tham số `--seed 221`; chạy 2 lần phải ra cùng kết quả.
  5. Chuyển `BurnRateForecastAPIView` và `web_views.py` sang engine mới (tạm gọi qua một hàm Service tối thiểu; Pha 4 sẽ chuẩn hóa).
- **Giải thích bắt buộc**:
  - Docstring `compute()`: liệt kê công thức của từng phương pháp, giải thích vì sao Huber trên chuỗi ngày chứ không phải chuỗi lũy kế (dẫn F6), và chỗ gán `status`.
  - Comment ngay chỗ `reindex`: vì sao phải kéo chuỗi đến `reference_date` (CS02).
  - Dán bảng backtest thật vào `analytics_engine_explained.md` §Burn-rate (tạo file nếu chưa có), kèm câu kết luận chọn phương pháp nào **dựa trên số**.
- **Test**: đủ 10 test ở plan §5.6, với giá trị tính tay đã kiểm chứng:
  - Chi đều: `2026-11-30`, hạn mức/ngày 47.619.
  - Có spike: Huber ≈ 50.000.
  - Chi cách ngày: mean = 25.000.
- **DoD**: test xanh; `evaluate_burn_rate.py` chạy được và tái lập; API burn-rate trả `status`, `meta.method`, `meta.version`.
- **Dừng và hỏi khi**: backtest cho thấy Huber **kém hơn** baseline trên đa số SV. Báo số liệu và đề xuất đổi phương pháp mặc định, không tự đổi.

### Pha 3 — W4.03: `SpendingAnomalyDetector` và `FinancialHealthScorer`

- **Nhánh**: `feat/m5-anomaly-health-score`
- **Đọc**: plan §6, CS07–CS12.
- **Làm**:
  1. `engines/anomaly_engine.py` — `SpendingAnomalyDetector`:
     - **Nhóm so sánh**: `(category_id)` nếu nhóm có ≥ 8 mẫu → nếu không thì toàn bộ giao dịch của user nếu ≥ 20 mẫu → nếu không thì `INSUFFICIENT_DATA`.
     - **Bỏ qua** giao dịch `is_fixed`. **Chỉ xét đuôi trên** (khoản chi lớn).
     - **Luật gắn cờ**: `M ≥ 3.5` **và** `x > Q3 + 1.5·IQR` **và** `x ≥ min_amount`.
     - **Khi MAD = 0**: dùng luật dự phòng ở F9 và thêm warning `mad_zero_fallback`.
     - Dùng vector hóa: `groupby(...).transform("median")`; tính MAD theo nhóm. Không dùng vòng lặp tính toán.
     - Mỗi anomaly có `reason` (câu tiếng Việt có số tiền, trung vị nhóm, ngưỡng, tên nhóm) và `comparison_group`.
     - Có `evaluate_candidate(history, candidate)` cho đường real-time; lịch sử **không chứa** chính giao dịch đang xét.
  2. `engines/health_score.py` — `FinancialHealthScorer`:
     - 5 thành phần theo plan §6.5, tính trên **tháng của `reference_date`**.
     - Thành phần thiếu dữ liệu thì loại ra và chuẩn hóa lại trọng số.
     - Trả breakdown gồm giá trị thô, điểm thành phần, trọng số và phần đóng góp.
     - Chọn `SavingStrategy` theo `risk_level`.
  3. `engines/risk_classifier.py`: chỉ giữ `SavingStrategy` và 2 chiến lược con; gỡ phần RF/MLP khỏi luồng chính (D2).
  4. `TransactionService.record_transaction` dùng `evaluate_candidate`.
  5. Viết script `scripts/evaluate_anomaly_seed.py`: chạy detector trên 6 SV seed, đối chiếu với 18 nhãn `INTENTIONAL_ANOMALY`, in precision, recall và danh sách cờ sai kèm `reason`.
- **Giải thích bắt buộc**:
  - Docstring giải thích công thức `M = 0.6745·(x − median)/MAD`: hằng 0,6745 từ đâu ra (để MAD tương đương độ lệch chuẩn khi dữ liệu có phân phối chuẩn), vì sao chọn ngưỡng 3,5, vì sao cần **cả hai** phép thử đồng ý.
  - Docstring `FinancialHealthScorer`: bảng thành phần, trọng số và **một ví dụ tính tay đầy đủ** (dùng ví dụ ở mục Test bên dưới).
  - Dán kết quả `evaluate_anomaly_seed.py` vào `analytics_engine_explained.md` §Anomaly.
- **Test**: đủ 13 test ở plan §6.6. Ví dụ health score đã tính tay:
  - Dữ liệu: ngân sách 4.500.000đ, `reference_date` = ngày 15 của tháng 30 ngày, chi từ đầu tháng 2.700.000đ, `days_until_exhaustion` = 10, số ngày còn lại trong tháng = 16, tỷ lệ chi không thiết yếu = 40%, tỷ lệ anomaly = 5%, thu từ đầu tháng 4.500.000đ.
  - Kỳ vọng từng thành phần: `budget_pace` = 80, `runway` = 62,5, `essential_mix` = 75, `anomaly_rate` = 50, `cashflow` = 100.
  - Tổng = 0,3·80 + 0,3·62,5 + 0,2·75 + 0,1·50 + 0,1·100 = 72,75 → làm tròn **73** → **WARNING**.
- **DoD**: test xanh; mọi ngưỡng là hằng có tên và xuất hiện trong `meta.params`; `version` được ghi vào message của alert.
- **Dừng và hỏi khi**: precision trên seed < 0,7 hoặc recall < 0,7. Báo số liệu và danh sách cờ sai trước khi chỉnh ngưỡng.

### Pha 4 — W4.04: `AnalyticsService` và 6 API

- **Nhánh**: `feat/m5-analytics-api`
- **Đọc**: plan §7, CS13–CS14.
- **Làm**:
  1. `services/analytics_service.py`:
     - `AnalyticsService` nhận repo qua `__init__` (Dependency Injection).
     - Các phương thức: `forecast_burn_rate`, `detect_anomalies`, `scan_anomalies` (`@transaction.atomic`, idempotent, chỉ xử lý `new_ids`, alert gắn `transaction_id`), `financial_health`, `spending_structure` (Pandas `groupby`/`pivot_table`, không gọi ML), `build_export`.
     - Dịch `InvalidEngineInputError` → `DomainValidationException`.
  2. `serializers/analytics_serializers.py`:
     - Query serializer: `start_date ≤ end_date`; khoảng thời gian ≤ 366 ngày; `lookback_days` trong khoảng 7–90; `export_format` là `ChoiceField`.
     - Serializer cho kết quả mới.
     - Hàm `envelope(serializer)` tạo schema `{success, status, message, data}`.
     - `ErrorEnvelopeSerializer`.
  3. `views/analytics_views.py`: 6 view mỏng theo plan §7.1/§7.2, `user_id` **chỉ** lấy từ `request.user.id`. Route cũ giữ làm alias với `deprecated=True`.
  4. `engines/exporters.py`:
     - Chống CSV injection: thêm `'` trước ô bắt đầu bằng `= + - @ \t \r`.
     - Excel có 2 sheet `GiaoDich` và `TongHop`.
     - Tên file `bao-cao-chi-tieu_{student_code}_{start}_{end}.{ext}` + header `filename*=UTF-8''...`.
  5. `web_views.py` dùng `AnalyticsService`. Cập nhật `postman/IE221_Collection.json` sang route chuẩn.
  6. Xóa alias tên lớp cũ (D4) sau khi grep không còn ai dùng.
- **Giải thích bắt buộc**:
  - Mỗi `@extend_schema` có `description` 1–2 câu (phương pháp và giới hạn) và một `OpenApiExample` lấy từ output thật của SV `24520001` với `reference_date` cố định.
  - Docstring `scan_anomalies` giải thích tính idempotent.
- **Test**: đủ 8 test ở plan §7.6, đặc biệt:
  - `test_api_matches_service_output`.
  - `test_other_user_data_never_leaks`: 2 user; user A gọi cả 6 API, có thêm `?user_id=<B>` → không thấy ID giao dịch nào của B.
  - `test_query_count_bounded`.
- **DoD**: cả 6 endpoint chạy trên Swagger với `24520001` và `24520004`; `grep -n "objects\." apps/finance/views/analytics_views.py` không ra kết quả nào.
- **Dừng và hỏi khi**: Swagger sinh warning schema mà không sửa được bằng serializer; hoặc thay đổi route làm vỡ dashboard.

### Pha 5 — Tài liệu cuối và Class Diagram

- **Nhánh**: `docs/m5-analytics-explained`
- **Làm**:
  1. Hoàn thiện `docs/analytics_engine_explained.md` theo plan §11.3 (8 mục). Cả 15 case study đều có output **trước/sau** chạy thật.
  2. Hoàn thiện `analytics_engine_contracts.md`: ví dụ JSON thật cho 3 engine.
  3. Cập nhật Class Diagram trang 03 theo plan §11.2. Có 2 cách:
     - Nếu sửa được file `.drawio` thì sửa và xuất lại PNG/PDF.
     - Nếu không, viết file `docs/class_diagram_m5_changes.md` mô tả chính xác các lớp, quan hệ, phương thức cần sửa, để nhóm tự vẽ.
  4. Cập nhật các tài liệu cũ đang mô tả sai: `ie221-project-conventions/SKILL.md` mục 3–4, `class_diagram_business_walkthrough.md` (Singleton, RF/MLP, HuberRegressor "pre-trained"), `docs/README.md`.
  5. Rà lại toàn bộ đáp án trong `m5_question_bank.md` cho khớp với code (file:dòng).

### Pha 6 (tùy chọn, làm khi nhóm đồng ý) — Dữ liệu thật

- **Nhánh**: `feat/m5-real-data-research`
- **Nguyên tắc**:
  - Mọi thứ chạy **offline** trong `scripts/research/`.
  - Dữ liệu tải về đặt ở `data/external/` (thêm vào `.gitignore`).
  - Thư viện thêm (nếu có) đặt trong `requirements-research.txt`.
  - Bạn **không** cần tài khoản Kaggle: nhóm tải tay rồi đặt file đúng chỗ. Nếu chưa có file thì dừng lại và hướng dẫn nhóm tải.
- **6A. Berka (PKDD'99, dữ liệu ngân hàng Séc thật đã ẩn danh)**. Nguồn: Kaggle `marceloventura/the-berka-dataset` (CC0), 8 file CSV, trong đó `trans.csv` khoảng 69 MB.
  1. **Đọc header thật trước, không giả định tên cột.** Có bản mirror đã dịch sang tiếng Anh, có bản giữ tiếng Séc. Theo tài liệu gốc: `loan.status` gồm A (đã trả xong), B (đã kết thúc nhưng không trả), C (đang chạy, ổn), D (đang chạy, nợ đọng); `trans` có `balance` và `k_symbol` (SIPO = hóa đơn gia đình, UVER = trả nợ, POJISTNE = bảo hiểm).
  2. `berka_prepare.py`: với mỗi khoản vay, tính đặc trưng **chỉ từ giao dịch trước ngày vay** (cửa sổ 90 ngày). Ví dụ đặc trưng: số dư nhỏ nhất / trung bình thu tháng, tỷ lệ chi/thu, hệ số biến thiên của chi theo ngày, tỷ trọng khoản cố định (`k_symbol` thuộc nhóm cố định), số ngày số dư dưới ngưỡng.
     - **Cảnh báo rò rỉ dữ liệu**: nếu dùng cả giao dịch sau ngày vay, chỉ riêng luật `min(balance) ≥ 0` đã tách được tốt/xấu 100%. Kết quả như vậy là vô nghĩa.
  3. `train_risk_berka.py`:
     - Nhãn: tốt (A, C) / xấu (B, D). Theo tài liệu, có khoảng 606 khoản tốt và 76 khoản xấu.
     - `StratifiedKFold(5)`, `random_state=221`, `class_weight="balanced"`.
     - So sánh 3 cách: luật đơn giản, LogisticRegression, RandomForest.
     - Báo F1, ROC-AUC, PR-AUC dạng trung bình ± độ lệch chuẩn qua các fold.
     - Xuất `artifacts/risk_rf_berka.joblib` và `artifacts/artifact_manifest.json` (nguồn dữ liệu, ngày train, phiên bản sklearn, danh sách đặc trưng, chỉ số đánh giá, sha256 của file).
  4. **Chỉ những đặc trưng tính được từ dữ liệu app** mới được dùng, để model áp được cho sinh viên. Phải ghi rõ hạn chế **lệch miền dữ liệu** (người vay ở Séc thập niên 1990 so với sinh viên VN); trong app, output ML chỉ là "tín hiệu tham khảo" đặt cạnh Health Score.
  5. `backtest_burn_rate_berka.py`: chọn tài khoản có ≥ 120 ngày dữ liệu; rolling-origin (ước lượng trên 30 ngày, dự báo số dư sau 14 ngày); báo MAE/MAPE của 4 phương pháp.
- **6B. IBM Credit Card Transactions** (Kaggle `ealtman2019/credit-card-transactions`, dữ liệu mô phỏng, file 2,35 GB). Chỉ lấy mẫu khoảng 50 user; dùng nhãn `Is Fraud?` làm nhãn gần đúng để đo precision/recall của `SpendingAnomalyDetector` theo (user, MCC). Phải ghi rõ: gian lận không đồng nghĩa với chi tiêu bất thường.
- **6C. Chronos-Bolt Tiny** (Hugging Face `amazon/chronos-bolt-tiny`, cần PyTorch): **chỉ** làm mốc so sánh trong backtest offline, **không** đưa vào Django.
- **Quyết định sau 6A**:
  - Nếu RF thắng LogisticRegression và luật đơn giản một cách rõ ràng → giữ `MLModelRegistry` để nạp `risk_rf_berka.joblib`, field ML hiển thị là "tham khảo".
  - Nếu không thắng → xóa registry (D3) và ghi kết luận vào tài liệu.

---

## 8. Chuẩn "giải thích" (bắt buộc cho mọi code bạn viết)

**Mục đích**: sinh viên đọc code phải trả lời được 3 tầng câu hỏi theo Block Model:
- Code **viết gì** (text).
- Khi chạy, dữ liệu **đi thế nào** (execution).
- Code **để làm gì, vì sao** (purpose).

**Docstring cho hàm/lớp có logic** (tiếng Việt, theo mẫu):

```python
def robust_z(values: pd.Series) -> pd.Series:
    """Tính robust z-score (modified z-score, Iglewicz & Hoaglin 1993) cho một nhóm số tiền.

    Vì sao:  mean/std bị chính khoản bất thường kéo lệch (masking); median/MAD thì không.
    Công thức: M = 0.6745 * (x - median) / MAD. Hằng 0.6745 làm MAD tương đương std khi phân phối chuẩn.
    Input:   values — số tiền (float, VNĐ) của CÙNG một nhóm so sánh, không rỗng.
    Output:  Series cùng index; NaN nếu MAD = 0 (bên gọi phải dùng luật dự phòng).
    Giới hạn: không có ý nghĩa với nhóm < 8 mẫu; chỉ dùng cho đuôi trên.
    Ví dụ:   [37k,38k,39k,40k,40k,41k,42k,43k,950k] → median 40.000, MAD 2.000, M(950k) ≈ 306,9.
    """
```

**Comment**: chỉ viết khi giải thích **vì sao** (một quyết định, một bẫy, một nguồn tham khảo). Không viết comment lặp lại điều code đã nói (ví dụ `# tăng i lên 1`).

**Mỗi mục trong `analytics_engine_explained.md`** có đủ: Bài toán → Input → Các bước xử lý (có sơ đồ luồng dạng chữ) → Công thức → Ví dụ tính tay → Số liệu chạy thật → Giới hạn → Câu hỏi vấn đáp liên quan (dẫn tới `m5_question_bank.md`).

**Ngôn ngữ**: câu ngắn, tiếng Việt phổ thông. Thuật ngữ tiếng Anh giữ nguyên lần đầu và kèm nghĩa, ví dụ "masking (che lấp)".

---

## 9. Mẫu báo cáo sau mỗi pha (bắt buộc)

```markdown
## Báo cáo Pha <N> — <tên>
**Nhánh**: feat/m5-...   **Commit**: <hash ngắn>

### Đã làm
- <file>: <thay đổi chính, 1 dòng>

### Bằng chứng
- `python -m pytest -q` → <dán dòng tổng kết, ví dụ "41 passed">
- <lệnh script> → <dán bảng/số liệu>

### Khác với plan (nếu có) và lý do
- ...

### Cần nhóm quyết định
- ...

### Câu hỏi trong m5_question_bank.md đã cập nhật đáp án
- Q2.3, Q4.1, ...

### Rủi ro / việc còn dở
- ...
```

**Mô tả PR**: dùng [.github/PULL_REQUEST_TEMPLATE.md](../.github/PULL_REQUEST_TEMPLATE.md), dán phần "Bằng chứng" ở trên vào.

---

## 10. Bẫy thường gặp (đã gặp thật trong dự án này)

| Bẫy | Biểu hiện | Cách tránh |
| :-- | :-- | :-- |
| Chia ngày theo UTC | Giao dịch sáng sớm rơi sang hôm trước | `tz_convert(tz)` **trước** `normalize()` |
| `resample` không phủ đến `reference_date` | Burn rate cao hơn thực tế | `reindex(pd.date_range(start, reference_date))` |
| `np.std` dùng `ddof=0` | z bị chặn trên ở `√(n−1)` | Dùng robust z; nếu vẫn dùng z cổ điển thì ghi rõ `ddof` |
| Huber trên chuỗi lũy kế | Không kháng được spike | Fit trên chuỗi chi theo ngày |
| MAD = 0 | Chia cho 0, cờ "vô cực" | Luật dự phòng F9 |
| `Decimal` lẫn `float` | `TypeError` hoặc sai số làm tròn | Chuyển kiểu đúng một lần ở biên engine |
| `json.dumps(Decimal)` | `TypeError` | `to_dict()` tự đổi kiểu |
| Query param của DRF luôn là chuỗi | `"30" < 7` lỗi | Validate bằng Serializer (`IntegerField`, `DateField`) |
| `date.today()` trong engine | Test chạy hôm nay xanh, mai đỏ | Truyền `reference_date` |
| Dùng `set` cho danh sách id | Thứ tự output thay đổi giữa các lần chạy | `sorted(...)` trước khi trả |
| `iterrows()` trong phép tính | Chậm, khó đọc | `groupby().transform`, `ewm`, phép tính vector |
| Tham số mặc định mutable (`def f(x=[])`) | Dữ liệu dính giữa các lần gọi | Dùng `None` hoặc `frozenset()` |
| Console Windows cp1252 | `UnicodeEncodeError` khi in chữ có dấu | Chạy `python -X utf8` |
| Tên file script trùng module chuẩn (`inspect.py`, `json.py`) | Import hỏng một cách khó hiểu | Đặt tên riêng, ví dụ `peek_artifacts.py` |

---

## 11. Bộ câu hỏi đi kèm

[m5_question_bank.md](m5_question_bank.md) có các câu hỏi theo từng phần (logic, cách thực thi, mục đích, kỹ thuật Python, thiết kế, trường hợp biên, dự đoán output, phản biện vấn đáp), kèm đáp án gợi ý soạn từ plan. **Trách nhiệm của bạn**: sau mỗi pha, sửa đáp án cho khớp với code thật, thêm dẫn chứng `file:dòng`. Câu nào code không còn khớp thì viết lại câu hỏi đó.
