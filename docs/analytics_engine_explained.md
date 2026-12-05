# Giải Trình Kỹ Thuật Module 5 — Analytics Engine (Bản Hoàn Chỉnh W4.01–W4.04)

> **Mục đích**: Tài liệu giải trình chi tiết bằng tiếng Việt giúp sinh viên IE221 hiểu sâu cả 3 tầng theo **Block Model** (**Text** — code viết gì, **Execution** — dữ liệu đi thế nào, **Function** — vì sao thiết kế như vậy) và trả lời vấn đáp dựa trên **100% số liệu chạy thật**.
> **Trạng thái**: Hoàn chỉnh toàn bộ 8 mục sau Pha 1–5 (6 REST API, 3 Engine thuần Python, 2 Exporter chống injection, 116 test xanh 100%).

---

## 1. Tổng quan pipeline và lý do phân tầng kiến trúc

```text
HTTP Request (JWT Bearer) -> urls.py (/api/v1/analytics/...)
   │
   ▼
View mỏng (apps/finance/views/analytics_views.py — 0 gọi Model.objects)
   │  1. Phân quyền IsStudentOwner (JWT) -> chỉ lấy user_id = request.user.id (chống IDOR)
   │  2. Validate query/body qua Serializer (không khai báo trường user_id)
   ▼
Service điều phối (apps/finance/services/analytics_service.py)
   │  1. DI 3 Repository (WalletRepository, BudgetRepository, TransactionRepository)
   │  2. Gọi Repository với `*, user_id` bắt buộc -> nhận Decimal & datetime aware
   │  3. Điều phối kết quả giữa các Engine (BurnRate -> HealthScore), @transaction.atomic khi scan
   │  4. Dịch InvalidEngineInputError -> DomainValidationException (HTTP 400 envelope)
   ▼
Engine thuần Python (apps/finance/engines/ — 0 import django / rest_framework)
   validate_transactions -> preprocess -> has_enough_data -> insufficient_result / compute
   │
   ▼
Dataclass bất biến (AnalysisResult + EngineMeta) -> .to_dict() -> APIResponse.success(...)
```

### Vì sao tách 4 lớp `View → Service → Repository → Engine`?
1. **Engine độc lập hoàn toàn với HTTP & DB**: kiểm chứng tự động bằng AST trong [test_engine_isolation.py:17](../tests/engines/test_engine_isolation.py#L17); chạy **64 unit test** trong `tests/engines/` hoàn toàn không cần SQLite/Django (~2.5s).
2. **Tái sử dụng 1 nguồn sự thật**: REST API ([analytics_views.py:326](../apps/finance/views/analytics_views.py#L326)), Web Dashboard MVT ([web_views.py:48](../apps/finance/views/web_views.py#L48)) và ghi giao dịch real-time ([transaction_service.py:92](../apps/finance/services/transaction_service.py#L92)) dùng chung một bộ Engine/Service.
3. **Kiểm soát phân quyền tập trung**: mọi truy vấn DB đều đi qua Repository với tham số `*, user_id` keyword-only (gọi thiếu ném `TypeError`).
4. **Dễ kiểm thử từng tầng độc lập**: tách riêng lỗi công thức thống kê (`tests/engines/`), lỗi nghiệp vụ/atomic (`tests/test_analytics_service.py`) và lỗi HTTP/IDOR/Swagger (`tests/test_analytics_api.py`).

---

## 2. Bảng kỹ thuật Python & framework đã áp dụng

| Kỹ thuật / Thư viện | Vị trí thực tế (`file:dòng`) | Lý do sử dụng |
| :--- | :--- | :--- |
| `abc.ABC` + Template Method (`@final analyze`) + `Generic[TResult]` | [base_analyzer.py:22-104](../apps/finance/engines/base_analyzer.py#L22-L104) | Ép mọi engine con đi qua `validate -> preprocess -> has_enough_data -> compute`; không thể quên xử lý thiếu dữ liệu. |
| `@dataclass(frozen=True, slots=True)` + `MappingProxyType` | [contracts.py:93-286](../apps/finance/engines/contracts.py#L93-L286) | Kết quả bất biến toàn phần (kể cả dict `params`), tiết kiệm RAM, so sánh `==` trực tiếp trong test. |
| `Enum` kế thừa `str` (`AnalysisStatus`, `RiskLevel`) | [contracts.py:20-52](../apps/finance/engines/contracts.py#L20-L52) | Chống chuỗi ma thuật, serialize JSON trực tiếp sang chuỗi chuẩn cho frontend. |
| `ZoneInfo("Asia/Ho_Chi_Minh")` + `tz_convert` trước `normalize` | [validation.py:278-283](../apps/finance/engines/validation.py#L278-L283), [preprocessing.py:67-76](../apps/finance/engines/preprocessing.py#L67-L76) | Sửa lỗi giao dịch 06:30 sáng giờ VN bị chia vào hôm qua theo UTC (CS05). |
| `resample("D").sum().reindex(..., fill_value=0)` | [preprocessing.py:78-88](../apps/finance/engines/preprocessing.py#L78-L88) | Lấp đủ mọi ngày `0đ` cho tới `reference_date` (CS02). |
| `Decimal` ở biên tiền & số dư; làm tròn `ROUND_HALF_UP` | [burn_rate_engine.py:44-81](../apps/finance/engines/burn_rate_engine.py#L44-L81), [contracts.py:72-73](../apps/finance/engines/contracts.py#L72-L73) | Tránh sai số dấu phẩy động khi cộng/trừ số dư và làm tròn đồng nguyên VNĐ ở JSON output. |
| `HuberRegressor` fit trên chuỗi **chi theo ngày** | [burn_rate_engine.py:409-424](../apps/finance/engines/burn_rate_engine.py#L409-L424) | Kháng nhiễu khoản chi đột biến; đánh giá bằng backtest 23/7 ngày thay vì trọng số viết tay (CS06). |
| Vector hóa `groupby().transform(...)` (Modified Z + IQR) | [anomaly_engine.py:215-249](../apps/finance/engines/anomaly_engine.py#L215-L249) | Tính median/MAD/Q1/Q3 theo nhóm danh mục không dùng vòng lặp; chống masking (CS07–CS09). |
| Pandas `groupby` + `pd.pivot_table` (0 gọi ML) | [analytics_service.py:438-492](../apps/finance/services/analytics_service.py#L438-L492) | Thống kê cơ cấu chi tiêu theo danh mục và theo tuần, xác minh không chạm `ModelRegistry`. |
| Strategy Pattern (`SavingStrategy`, `BaseReportExporter`) | [risk_classifier.py:16-71](../apps/finance/engines/risk_classifier.py#L16-L71), [exporters.py:68-221](../apps/finance/engines/exporters.py#L68-L221) | Mở rộng thêm chiến lược tiết kiệm hoặc định dạng PDF mà không sửa code cũ (Open/Closed). |
| `*, user_id` keyword-only + `@transaction.atomic` + `bulk_update` | [transaction_repo.py:96-217](../apps/finance/repositories/transaction_repo.py#L96-L217), [analytics_service.py:200-278](../apps/finance/services/analytics_service.py#L200-L278) | Chống gọi thiếu `user_id`, đảm bảo `scan_anomalies` idempotent & rollback toàn phần khi lỗi. |
| `sanitize_spreadsheet_cell` + RFC 5987 `Content-Disposition` | [exporters.py:26-45](../apps/finance/engines/exporters.py#L26-L45), [analytics_service.py:605-614](../apps/finance/services/analytics_service.py#L605-L614) | Chống CSV/Excel formula injection (`= + - @ \t \r`) và hỗ trợ tên file tiếng Việt đa trình duyệt. |
| `drf-spectacular` `envelope()` + `ErrorEnvelopeSerializer` | [analytics_serializers.py:259-289](../apps/finance/serializers/analytics_serializers.py#L259-L289) | Schema OpenAPI 3 khớp 100% JSON thật (`0` warnings khi `--validate --fail-on-warn`). |
| Kiểm tra cô lập bằng `ast.parse` & chống N+1 | [test_engine_isolation.py:17](../tests/engines/test_engine_isolation.py#L17), [test_analytics_api.py:241](../tests/test_analytics_api.py#L241) | Khóa vĩnh viễn ranh giới Engine thuần Python và giới hạn `<= 5` câu SQL trên `burn-rate`. |

---

## 3. Burn-Rate Forecaster (`BurnRateForecaster` — W4.02)

### 3.1. Bài toán & Luồng xử lý
Ước lượng tốc độ chi tiêu sinh hoạt biến đổi mỗi ngày trong cửa sổ gần nhất (mặc định 30 ngày) để tính: (1) **số dư khả dụng** sau khi trừ hóa đơn định kỳ đang chờ; (2) **ngày dự kiến cạn ví**; (3) **hạn mức chi an toàn mỗi ngày** tới cuối tháng.

```text
records ──► validate_transactions (chuyển TZ VN, lọc > 0)
        ──► preprocess (lọc <= reference_date, chọn effective_start = max(earliest, ref - lookback + 1))
        ──► has_enough_data?
              ├─ NO (days_observed < 7 hoặc 0 < active_days < 3, với available_balance > 0)
              │     ──► insufficient_result(): status=INSUFFICIENT_DATA, ngày cạn=None, vẫn trả hạn mức/ngày
              └─ YES
                    ──► split_fixed_variable() ──► fixed_costs_in_window + variable_df
                    ──► to_local_daily_series() (tz_convert -> normalize -> resample('D').sum -> reindex tới ref)
                    ──► Tính 4 phương pháp (mean, ewm, huber, linear) trên chuỗi chi theo ngày
                    ──► Áp bảng biên: NON_POSITIVE_BALANCE / ZERO_BURN / beyond_horizon / OK
```

### 3.2. Công thức 4 phương pháp & Lý do fit Huber trên chuỗi ngày
Đặt $y_0, y_1, \dots, y_{T-1}$ là tổng chi biến đổi mỗi ngày trong cửa sổ quan sát ($T = \text{days\_observed}$):
1. **`mean_baseline`**: $\hat{b}_{\text{mean}} = \frac{1}{T}\sum_{t=0}^{T-1} y_t$ (mặc định khi $7 \le T < 14$ hoặc dự phòng khi Huber âm/NaN).
2. **`ewm_baseline`** (`span=7, adjust=False`): $s_t = 0{,}25 y_t + 0{,}75 s_{t-1}$, $\hat{b}_{\text{ewm}} = s_{T-1}$.
3. **`huber_daily_trend`** (**mặc định khi $T \ge 14$**): fit `HuberRegressor(epsilon=1.35)` trên $(t, y_t)$ và lấy giá trị dự báo tại $t = T - 1$.
   - **Vì sao KHÔNG fit trên chuỗi lũy kế?** Trên chuỗi chi theo ngày, một ngày chi đột biến 1.500.000đ là 1 điểm ngoại lai nên Huber hạ trọng số và giữ nguyên mức nền `50.000đ`. Trên chuỗi lũy kế, spike đó tạo thành **bậc thang** dịch toàn bộ các điểm sau lên cao nên Huber mất tác dụng kháng nhiễu (slope nhảy lên `121.995đ`).
4. **`linear_daily_trend`**: OLS trên $(t, y_t)$ để đối chiếu.

### 3.3. Kết quả Backtest chạy thật (23 ngày ước lượng / 7 ngày kiểm tra)

Lệnh chạy tái lập:
```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_burn_rate.py --seed 221
```

| SV | Mean MAE (đ) | EWM MAE (đ) | Huber MAE (đ) | Linear MAE (đ) | Huber MAPE* (%) | Tốt nhất (MAE) |
| :-- | --: | --: | --: | --: | --: | :-- |
| 24520001 | 431,118 | 408,354 | **407,512** | 414,967 | 45.8% | `huber_daily_trend` |
| 24520002 | 33,000 | 31,416 | **27,736** | 29,623 | 47.5% | `huber_daily_trend` |
| 24520003 | 446,652 | 421,112 | **417,698** | 435,248 | 134.7% | `huber_daily_trend` |
| 24520004 | 389,863 | 390,730 | 395,501 | **386,643** | 35.1% | `linear_daily_trend` |
| 24520005 | 418,664 | 403,125 | **400,278** | 414,817 | 68.3% | `huber_daily_trend` |
| 24520006 | **32,074** | 39,891 | 44,380 | 41,351 | 293.4% | `mean_baseline` |
| **Trung bình (6 SV)** | **291,895** | **282,438** | **282,184** | **287,108** | **104.1%** | **`huber_daily_trend`** |

*Kết luận định lượng*: `huber_daily_trend` thắng **4/6 SV** và đạt MAE trung bình thấp nhất (`282.184đ/ngày`), đồng thời kháng spike vượt trội (`104.829đ` vs `mean_baseline 235.233đ` ở SV `24520001` trên DB seed).

### 3.4. Bảng trường hợp biên & Giới hạn

| Điều kiện | `status` | `predicted_exhaustion_date` | `recommended_daily_limit` | Warning |
| :--- | :--- | :--- | :--- | :--- |
| `available_balance <= 0` | `NON_POSITIVE_BALANCE` | `reference_date` | `0` | — |
| `days_observed < 7` hoặc `active_days < 3` | `INSUFFICIENT_DATA` | `null` | `usable_balance / remaining_days` | — |
| `daily_burn_rate <= 0` (chỉ có chi cố định) | `ZERO_BURN` | `null` | `usable_balance / remaining_days` | — |
| `days_until_exhaustion > 365` | `OK` | `null` | bình thường | `beyond_horizon` |
| Huber cho slope âm / NaN | `OK` (rơi về `mean_baseline`) | theo `mean_baseline` | bình thường | `huber_fallback_to_mean` |

- **Giới hạn**: (1) Kiểu chi cách ngày 50k/0đ xen kẽ Huber cho `22.583đ` (thấp hơn mean `25.000đ` ~10%); (2) Không tự dự báo chi mùa vụ (Tết, học phí đầu kỳ) — khoản biết trước cần khai báo trong `RecurringBill`; (3) Phụ thuộc việc sinh viên ghi chép đủ giao dịch.

---

## 4. Spending Anomaly Detector (`SpendingAnomalyDetector` — W4.03)

### 4.1. Phân cấp nhóm so sánh & Công thức

```text
records ──► validate_transactions ──► preprocess (lọc <= ref, tách bỏ is_fixed)
        ──► Phân cấp nhóm vector hóa bằng groupby().transform("count"):
              ├─ n_category >= 8      ──► comparison_group = "category"
              ├─ ngược lại n_user>=20 ──► comparison_group = "user_all"
              └─ ít hơn nữa           ──► INSUFFICIENT_DATA (không gắn cờ)
        ──► Luật gắn cờ (chỉ đuôi trên):
              ├─ MAD > 0:  M >= 3.5  AND  x > Q3 + 1.5*IQR  AND  x >= 100.000đ
              └─ MAD == 0: x > Q3 + 1.5*IQR  AND  x >= 3*median  AND  x >= 100.000đ (+ mad_zero_fallback)
        ──► Sinh câu `reason` tiếng Việt kèm số tiền, trung vị, rào IQR, tên nhóm
```

- **Modified Z-Score** (Iglewicz & Hoaglin, 1993):
  $$M_i = \frac{0{,}6745 \cdot (x_i - \text{median})}{\text{MAD}}, \qquad \text{MAD} = \text{median}(|x_j - \text{median}|)$$
- **Đường real-time (`evaluate_candidate`)**: [transaction_service.py:104](../apps/finance/services/transaction_service.py#L104) đánh giá giao dịch mới dựa trên lịch sử **không chứa chính nó** trước khi lưu DB; còn `scan_anomalies` cập nhật hàng loạt idempotent trong `@transaction.atomic`.

### 4.2. Kết quả đối chiếu thật với 18 nhãn `INTENTIONAL_ANOMALY` trên 6 SV seed

Lệnh chạy:
```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_anomaly_seed.py
```

| SV | EXPENSE | Biến đổi xét | Nhãn thật | Cờ hệ thống | TP | FP | FN | Precision | Recall |
| :-- | --: | --: | --: | --: | --: | --: | --: | --: | --: |
| 24520001 | 195 | 156 | 5 | 5 | 5 | 0 | 0 | 1.000 | 1.000 |
| 24520002 | 160 | 138 | 1 | 1 | 1 | 0 | 0 | 1.000 | 1.000 |
| 24520003 | 161 | 144 | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 |
| 24520004 | 161 | 139 | 5 | 5 | 5 | 0 | 0 | 1.000 | 1.000 |
| 24520005 | 161 | 143 | 3 | 4 | 3 | 1 | 0 | 0.750 | 1.000 |
| 24520006 | 160 | 141 | 1 | 2 | 1 | 1 | 0 | 0.500 | 1.000 |
| **Tổng (6 SV)** | **998** | **861** | **18** | **20** | **18** | **2** | **0** | **0.9000** | **1.0000** |

- **Chỉ số tổng hợp**: **`Precision = 0.9000` (18/20)**, **`Recall = 1.0000` (18/18)**, **`F1 = 0.9474`**.
- **Giới hạn**: chưa xét thời điểm (khuya) hay tần suất chi liên tiếp trong ngày; danh mục `< 8` mẫu phải rơi về mặt bằng chung `user_all`; khoản `< 100.000đ` chủ động không cảnh báo để giảm ồn.

---

## 5. Financial Health Score (`FinancialHealthScorer` — W4.03)

### 5.1. Bảng 5 thành phần & Trọng số (tính riêng tháng của `reference_date`)

| Thành phần | Trọng số | Công thức quy đổi `0..100` | Khi thiếu dữ liệu |
| :--- | :-: | :--- | :--- |
| `budget_pace` | 30% | `pace = spent_mtd / (budget * day / days_in_month)`; `<= 1 -> 100`, tuyến tính về `0` tại `pace >= 2` | Loại + chuẩn hóa lại trọng số (`missing_monthly_budget`) |
| `runway` | 30% | `min(days_until_exhaustion / remaining_days, 1) * 100`; `NON_POSITIVE_BALANCE -> 0` | Loại + chuẩn hóa lại (`missing_runway_forecast`) |
| `essential_mix` | 20% | `non_ess <= 30% -> 100`, tuyến tính về `0` tại `>= 70%` | Loại khi chưa có giao dịch chi trong tháng |
| `anomaly_rate` | 10% | `100 * (1 - min(anomaly_rate / 0.10, 1))` | Loại khi chưa có giao dịch chi trong tháng |
| `cashflow` | 10% | `(income_mtd - spent_mtd) / income_mtd` kẹp `[-1, 0.2]` ánh xạ tuyến tính `0..100` | Loại + chuẩn hóa lại (`missing_monthly_income`) |

- **Dải phân loại & Strategy Pattern**: `>= 75 -> SAFE` (`BalancedEarlyMonthStrategy`), `50–74 -> WARNING`, `< 50 -> HIGH_RISK_BROKE` (`EmergencyEndOfMonthStrategy`, giới hạn chi còn `0.75x` hạn mức chuẩn).

### 5.2. Ví dụ tính tay đầy đủ khớp 100% output API (SV `24520001`, `seed=221`, `reference_date=2026-11-23`)

Dữ liệu thật từ `GET /api/v1/analytics/financial-health/?reference_date=2026-11-23` của SV **24520001 (Trương Huy Hoàng)**:
- Tháng 11/2026 có 30 ngày; ngày tham chiếu = **23**, còn lại **8 ngày** trong tháng (`23..30`).
- Ngân sách tháng 11 = `4.500.000đ`; chi MTD = `6.209.000đ` (75 giao dịch: thiết yếu `3.438.000đ` = `55.37%`, không thiết yếu `2.771.000đ` = `44.63%`, có `1` giao dịch anomaly); thu nhập MTD = `1.200.000đ`; `days_until_exhaustion = 38` (từ `BurnRateForecaster`).

| Thành phần | Tính tay | Điểm (`score`) | Trọng số | Đóng góp |
| :--- | :--- | --: | --: | --: |
| `budget_pace` | `expected = 4.500.000 * 23/30 = 3.450.000đ` → `pace = 6.209.000 / 3.450.000 = 1.7997` → `100 * (2 - 1.7997)` | **20.03** | 0.30 | **6.01** |
| `runway` | `38 / 8 = 4.75` → `min(4.75, 1) * 100` | **100.00** | 0.30 | **30.00** |
| `essential_mix` | `100 * (70 - 44.63) / (70 - 30)` | **63.43** | 0.20 | **12.69** |
| `anomaly_rate` | `1 / 75 = 0.01333` → `100 * (1 - 0.01333 / 0.10)` | **86.67** | 0.10 | **8.67** |
| `cashflow` | `(1.200.000 - 6.209.000) / 1.200.000 = -4.1742` → kẹp `-1.0` → `0.0` | **0.00** | 0.10 | **0.00** |
| **Tổng cộng** | `6.01 + 30.00 + 12.69 + 8.67 + 0.00 = 57.37` → làm tròn nguyên | **57** | **1.00** | **`WARNING`** |

- Chiến lược được chọn: `EMERGENCY_SURVIVAL`, `recommended_daily_cap = 0.75 * 500.000 = 375.000đ/ngày`.
- **Minh họa chuẩn hóa lại trọng số (SV `24520004` tại `2026-11-23`)**: không có thu nhập MTD nên `cashflow` bị loại, 4 thành phần còn lại tự chuẩn hóa trọng số từ `0.3/0.3/0.2/0.1` (tổng `0.9`) thành `0.3333 / 0.3333 / 0.2222 / 0.1111` (tổng `1.0`), ra điểm **`51/100` (`WARNING`, `cap = 91.875đ/ngày`)**.

---

## 6. 15 Case Study — Trước / Sau Chạy Thật & Test Bảo Vệ

| CS | Tình huống thực tế | Trước khi sửa (Code cũ lỗi thật) | Sau khi sửa (Output chạy thật) | Test bảo vệ (`file:dòng`) |
| :-: | :--- | :--- | :--- | :--- |
| **CS01** | SV mới chỉ có 1 giao dịch 40.000đ, số dư 2.000.000đ | Suy đoán burn `40.000đ/ngày` → "cạn ví sau 50 ngày" (độ tin cậy giả) | `status="INSUFFICIENT_DATA"`, `predicted_exhaustion_date=None`, vẫn trả `recommended_daily_limit` | [test_burn_rate.py:264](../tests/engines/test_burn_rate.py#L264) |
| **CS02** | Chi 15 ngày đầu 60k/ngày, 15 ngày cuối về quê không chi | `resample` dừng ở ngày 15 → burn = `60.000đ` (gấp đôi thực tế) | `reindex` kéo đủ tới `reference_date` → `days_observed=30`, `mean_baseline=30.000đ` | [test_burn_rate.py:91](../tests/engines/test_burn_rate.py#L91) |
| **CS03** | Đóng tiền phòng KTX 450.000đ ngày 3 + hóa đơn chờ | Trộn 450k vào chi hằng ngày làm đỏ cảnh báo; bỏ quên hóa đơn chờ | `fixed_costs_in_window=450.000`, `daily_burn_rate=50.000đ`; hóa đơn chờ trừ vào `available_balance` | [test_burn_rate.py:108-151](../tests/engines/test_burn_rate.py#L108-L151) |
| **CS04** | Số dư `0`/âm, chỉ có chi cố định, hoặc cạn sau > 365 ngày | Dễ chia cho 0 hoặc trả ngày quá xa/trong quá khứ | Trả tường minh `NON_POSITIVE_BALANCE`, `ZERO_BURN`, hoặc `OK` + warning `beyond_horizon` (`date=None`) | [test_burn_rate.py:194-298](../tests/engines/test_burn_rate.py#L194-L298) |
| **CS05** | Ăn sáng 06:30 VN (`2026-11-04T23:30:00Z`) | Chia ngày theo UTC nên tính nhầm vào ngày `2026-11-04` | `tz_convert(VN_TZ)` trước `normalize()` → gom đúng vào `2026-11-05` (`50.000đ`), `2026-11-04` = `0` | [test_burn_rate.py:300](../tests/engines/test_burn_rate.py#L300) |
| **CS06** | 30 ngày × 50k + 1 ngày spike 1.500.000đ; artifact cũ viết tay `[0.45, 0.55]` | Không có script train; fit lũy kế cho slope `121.995đ`; mean bị kéo lên `100.000đ` | Fit `HuberRegressor` trên chuỗi ngày: `huber=50.000đ` (so với `mean=100.000đ`, `linear=104.839đ`); backtest thắng 4/6 SV | [test_burn_rate.py:153](../tests/engines/test_burn_rate.py#L153) |
| **CS07** | Masking: 14 khoản 35–48k + 3 khoản 900k/950k/1tr; nhóm nhỏ `n <= 7` | Z cổ điển (`ddof=0`) chỉ đạt `2.01 / 2.16 / 2.30` (< 2.5, lọt hết); `n <= 7` luôn bị chặn bởi `√(n-1)` | Robust M đạt `144.5 / 152.9 / 161.4`, rào IQR `59.000đ` → bắt cả 3; `n <= 7` trả `INSUFFICIENT_DATA` | [test_anomaly_detector.py:69-133](../tests/engines/test_anomaly_detector.py#L69-L133) |
| **CS08** | 15 bữa cơm cố định 40.000đ (`MAD = 0`) + khoản 200.000đ | Chia cho `MAD = 0` gây vô cực / lỗi | Kích hoạt luật dự phòng `x > 40k AND x >= 3*40k AND x >= 100k`, gắn cờ + warning `mad_zero_fallback` | [test_anomaly_detector.py:135](../tests/engines/test_anomaly_detector.py#L135) |
| **CS09** | Học phí 1.050.000đ giữa các khoản học phí ~800k, đứng cạnh tiền cơm ~40k | So toàn cục khiến mọi khoản học phí/sách bị gắn cờ oan | Nhóm so sánh theo danh mục (`comparison_group="category"`): học phí 1.050k **không** bị cờ oan | [test_anomaly_detector.py:91](../tests/engines/test_anomaly_detector.py#L91) |
| **CS10** | `IsolationForest` 1 chiều trên cột `amount` | `predict([[5000]]) = -1` (gắn cờ cả khoản 5.000đ!) | Gỡ IF 1 chiều khỏi luồng mặc định; chỉ xét đuôi trên với sàn `100.000đ` (`60.000đ` không bị cờ) | [test_anomaly_detector.py:170](../tests/engines/test_anomaly_detector.py#L170) |
| **CS11** | Tháng trước chi rất mạnh, tháng này chi rất tiết kiệm | Code cũ cộng cả 60 ngày (`17.688.000đ / 4.500.000đ = 3.93`) → luôn điểm thấp | `FinancialHealthScorer` lọc đúng tháng `reference_date` → `budget_pace = 100.0`, không bị tháng trước ảnh hưởng | [test_health_score.py:101](../tests/engines/test_health_score.py#L101) |
| **CS12** | Người dùng bấm "Quét bất thường" 2 lần liên tiếp | Lần 2 sinh thêm bản ghi `BudgetAlertLog` trùng lặp | `scan_anomalies` idempotent trong `@transaction.atomic`: lần 2 `newly_flagged = []`, tổng alert giữ nguyên `1` | [test_analytics_engine.py:69](../tests/test_analytics_engine.py#L69) |
| **CS13** | Tấn công IDOR: User A gọi 6 API kèm `?user_id=<UUID của B>` | Nguy cơ rò rỉ dữ liệu nếu endpoint đọc `user_id` từ query | Serializer không có trường `user_id`; View luôn lấy `request.user.id`; Repo ép `*, user_id` → 0 dữ liệu của B lọt ra | [test_analytics_api.py:129](../tests/test_analytics_api.py#L129) |
| **CS14** | Ghi chú chứa `=HYPERLINK("http://evil.example","Click")` khi xuất CSV/Excel | Mở file Excel có thể kích hoạt link độc / công thức DDE | `sanitize_spreadsheet_cell` chèn `'` → `'=HYPERLINK(...)` ở cả CSV (`utf-8-sig`) và Excel 2 sheet `GiaoDich`/`TongHop`; header chuẩn RFC 5987 | [test_analytics_api.py:253](../tests/test_analytics_api.py#L253) |
| **CS15** | Engine dính `django.conf.settings` & nguy cơ N+1 SQL query | Không thể test Engine nếu không chạy Django; View gọi ORM rải rác | AST xác nhận `0` import Django trong `engines/` (64 test thuần Python); `burn-rate` chạy `<= 5` SQL query kể cả JWT | [test_engine_isolation.py:17](../tests/engines/test_engine_isolation.py#L17), [test_analytics_api.py:241](../tests/test_analytics_api.py#L241) |

---

## 7. Bảo mật, Hiệu năng & Cách tái lập Demo

### 7.1. Lớp bảo vệ dữ liệu & an toàn
- **Chống IDOR 3 tầng**: (1) Serializer không nhận `user_id`; (2) View luôn truyền `user_id=request.user.id` từ JWT; (3) Repository ép `*, user_id` keyword-only không giá trị mặc định.
- **Chống CSV/Excel Injection**: `FORMULA_INJECTION_PREFIXES = ("=", "+", "-", "@", "\t", "\r")` được vô hiệu hóa bằng tiền tố `'` trước khi ghi CSV và Excel; tên file ASCII an toàn kèm `filename*=UTF-8''...` (RFC 5987).
- **Chống N+1 SQL**: `TransactionRepository.get_expense_history` dùng `.select_related("wallet", "category").values(...)` (1 câu JOIN duy nhất), giúp toàn bộ `GET /api/v1/analytics/burn-rate/` kèm xác thực JWT chỉ tốn tối đa **5 câu SQL** (`test_query_count_bounded`).

### 7.2. Lệnh tái lập 100% kết quả demo
```powershell
# 1. Tạo lại dữ liệu mẫu Khóa 2024 (6 SV 24520001..24520006 + 1 Admin) với seed cố định 221
.\.venv\Scripts\python.exe manage.py seed_data --reset --seed 221

# 2. Chạy server local và kiểm tra Swagger UI / Web Dashboard
.\.venv\Scripts\python.exe manage.py runserver
# -> Swagger UI: http://127.0.0.1:8000/api/schema/swagger/
# -> Dashboard:  http://127.0.0.1:8000/dashboard/?student=24520001&reference_date=2026-11-23
```
*(Truyền cố định `reference_date=2026-11-23` bảo đảm mọi số liệu hiển thị khi bảo vệ khớp 100% với slide và báo cáo).*

---

## 8. Cẩm nang vấn đáp nhanh (12 câu trọng tâm)

| # | Câu hỏi giảng viên hay hỏi | Trả lời ngắn gọn (có bằng chứng) | Tham chiếu sâu |
| :-: | :--- | :--- | :--- |
| 1 | **Vì sao không dùng Z-score cổ điển?** | Mean/std bị chính outlier kéo lên (masking: 3 khoản 0,9–1tr cho `z = 2.01–2.30 < 2.5`) và `ddof=0` bị chặn trên ở `√(n-1)` nên `n <= 7` không bao giờ chạm `2.5`. Modified Z (median/MAD) miễn nhiễm với masking. | `Q5.2`–`Q5.4` |
| 2 | **Vì sao bỏ `IsolationForest` khỏi luồng mặc định?** | Artifact cũ chỉ dùng 1 đặc trưng `amount`, gắn cờ cả khoản `5.000đ` và khó giải thích. Khi chỉ có 1 chiều, Modified Z + IQR theo danh mục vừa chính xác (`Precision 0.90 / Recall 1.00`) vừa giải thích được thành câu tiếng Việt. | `Q5.11` |
| 3 | **Vì sao bỏ `RandomForest`/`MLP` của `RiskClassifier`?** | Không có tập dữ liệu nhãn thật & script huấn luyện nên không trả lời được độ chính xác. Thay bằng `FinancialHealthScorer` 5 thành phần minh bạch; chỉ đưa ML vào nếu train trên dữ liệu ngân hàng thật (Berka, Pha 6). | `Q11.1` |
| 4 | **Nói "load-only" mà sao `BurnRateForecaster` lại fit `HuberRegressor` lúc request?** | Load-only áp dụng cho model học từ cả tập cohort nặng. Ở đây Huber chỉ fit trên chuỗi `<= 30–90` điểm của chính 1 user (vài ms, xác định) để thay trọng số viết tay cũ, đã chứng minh thắng MAE ở 4/6 SV qua backtest. | `Q4.5` |
| 5 | **Vì sao fit Huber trên chuỗi ngày chứ không phải chuỗi lũy kế?** | Trên chuỗi lũy kế, 1 ngày đột biến tạo thành bậc thang dịch tất cả các ngày sau lên, khiến Huber bị kéo slope lên `121.995đ` thay vì `50.000đ`. | `Q4.3` |
| 6 | **Nếu user chỉ có 1–2 giao dịch thì sao?** | `Template Method` gọi `has_enough_data()` → trả `status = INSUFFICIENT_DATA`, `predicted_exhaustion_date = null` (không dự báo bừa), nhưng vẫn trả `recommended_daily_limit` từ số dư khả dụng. | `Q4.6`, `Q4.7` |
| 7 | **Chứng minh Engine độc lập với HTTP/Django thế nào?** | Hai bằng chứng chạy được: (1) `test_engines_do_not_import_django` phân tích AST mọi file `engines/*.py` (0 import `django`/`rest_framework`); (2) 64 test trong `tests/engines/` chạy không có `@pytest.mark.django_db`. | `Q1.3`, `Q10.1` |
| 8 | **Singleton `MLModelRegistry` dùng để làm gì, khi nào bỏ?** | Cache model chỉ đọc trên RAM (bảo vệ bằng `threading.Lock`) để tránh `joblib.load` lặp lại mỗi request. Theo D3 chỉ giữ khi có artifact thật: Pha 6 đã train RandomForest trên Berka (ROC-AUC 0,807) nên registry **được giữ ở v2.1** để nạp `risk_rf_berka.joblib` ([model card](ml_risk_berka_model_card.md)). | `Q7.1`, `Q7.2` |
| 9 | **`IsStudentOwner.has_object_permission` có chạy ở 6 API analytics không?** | **Không.** `APIView` không gọi `get_object()`. Bảo mật dữ liệu thực sự nằm ở `user_id = request.user.id` từ JWT + Repository ép `*, user_id` keyword-only (`test_other_user_data_never_leaks`). | `Q8.9`, `Q8.1` |
| 10 | **Hai request gọi `POST /anomalies/scan/` cùng lúc thì sao?** | `scan_anomalies` idempotent khi gọi tuần tự nhờ `new_ids` + `create_anomaly_alert_if_absent` trong `@transaction.atomic`. Nếu chạy đồng thời cùng mili giây có thể race condition — xử lý triệt để bằng `select_for_update` hoặc `UniqueConstraint` mức DB. | `Q8.3`, `Q11.5` |
| 11 | **Đổi `Decimal` sang `float` trong Engine có làm mất tiền không?** | Không. Engine chỉ đọc để tính thống kê, không ghi số dư. Mọi phép cộng/trừ số dư ví ở Service đều dùng `Decimal` trong `@transaction.atomic` + `select_for_update`. | `Q3.4`, `Q11.7` |
| 12 | **Burn-rate có dự báo được Tết hay đợt đóng học phí đầu kỳ không?** | Không — cửa sổ 30 ngày không đủ học tính mùa vụ. Khoản lớn biết trước được đưa vào `RecurringBill` để trừ thẳng vào `available_balance`. | `Q11.2` |

*(Xem đầy đủ 90 câu hỏi & bài tập PRIMM tại [m5_question_bank.md](m5_question_bank.md)).*
