# Giải Trình Kỹ Thuật Module 5 — Analytics Engine

> **Mục đích**: Tài liệu giải thích chi tiết bằng tiếng Việt giúp thành viên IE221 hiểu sâu cả 3 tầng (**Text — viết gì**, **Execution — dữ liệu đi thế nào**, **Function — vì sao làm vậy**) và trả lời vấn đáp dựa trên **số liệu chạy thật**.
> **Trạng thái cập nhật**: Hoàn thành phần **Tổng quan** & **Burn-Rate Forecaster (Pha 2 — W4.02)**. Các mục **Spending Anomaly Detector**, **Financial Health Score**, **CS07–CS15** và **API/Bảo mật** được đánh dấu `TODO` cho Pha 3–5.

---

## 1. Tổng quan pipeline và phân tầng kiến trúc

```text
HTTP GET /api/v1/analytics/burn-rate/?reference_date=2026-11-23&lookback_days=30
   │
   ▼
View (apps/finance/views/analytics_views.py)
   │  1. Phân quyền IsStudentOwner (JWT) -> lấy user_id = request.user.id
   │  2. Parse & kiểm tra query bằng Serializer (BurnRateQuerySerializer)
   ▼
Service (apps/finance/services/analytics_service.py)
   │  1. Repository lấy số dư ví (Decimal), danh mục cố định, hóa đơn chờ, lịch sử chi EXPENSE
   │  2. Khởi tạo BurnRateForecaster(reference_date=..., current_balance=..., ...)
   │  3. Gọi forecaster.analyze(records) -> dịch InvalidEngineInputError sang HTTP 400 nếu có
   ▼
Engine thuần Python (apps/finance/engines/ — KHÔNG import Django/DRF)
   validate_transactions -> preprocess -> has_enough_data -> insufficient_result / compute
   │
   ▼
BurnRateResult (dataclass frozen=True, slots=True) -> .to_dict() -> APIResponse.success(...)
```

### Vì sao tách 4 lớp `View → Service → Repository → Engine`?
- **Engine độc lập HTTP/DB**: kiểm chứng tự động bằng AST trong [test_engine_isolation.py](../tests/engines/test_engine_isolation.py#L17); chạy 37 unit test không cần SQLite/Django.
- **Tái sử dụng nhất quán**: cả REST API ([analytics_views.py:33](../apps/finance/views/analytics_views.py#L33)) và Web Dashboard MVT ([web_views.py:48](../apps/finance/views/web_views.py#L48)) cùng gọi qua `AnalyticsService` ([analytics_service.py:38](../apps/finance/services/analytics_service.py#L38)) thay vì tự khởi tạo engine ở View.
- **Bảo vệ rò rỉ dữ liệu theo user**: mọi hàm Repository mới (`get_expense_history`, `get_fixed_category_ids`, `get_pending_fixed_bills_total`) đều bắt buộc `user_id` dạng keyword-only.

---

## 2. Bảng kỹ thuật Python & thư viện đã áp dụng (Pha 1–2)

| Kỹ thuật / Thư viện | Vị trí trong code | Lý do sử dụng |
| :--- | :--- | :--- |
| `abc.ABC` + Template Method (`@final analyze`) | [base_analyzer.py:25-124](../apps/finance/engines/base_analyzer.py#L25-L124) | Cố định thứ tự `validate -> preprocess -> has_enough_data -> compute`; lớp con không thể quên kiểm tra đầu vào hay thiếu dữ liệu. |
| `@dataclass(frozen=True, slots=True)` + `MappingProxyType` | [contracts.py:93-185](../apps/finance/engines/contracts.py#L93-L185) | Kết quả bất biến toàn phần (kể cả dict `params`, `method_comparison`), không thể bị View sửa nhầm. |
| `Enum` kế thừa `str` (`AnalysisStatus`) | [contracts.py:20-38](../apps/finance/engines/contracts.py#L20-L38) | Chống chuỗi ma thuật, so sánh trực tiếp với chuỗi và serialize JSON tự nhiên. |
| `ZoneInfo` + `tz_convert` trước `normalize` | [validation.py:278-283](../apps/finance/engines/validation.py#L278-L283), [preprocessing.py:67-76](../apps/finance/engines/preprocessing.py#L67-L76) | Sửa triệt để lỗi giao dịch 06:30 sáng giờ VN bị xếp nhầm sang hôm qua theo UTC (F4). |
| `resample("D").sum().reindex(..., fill_value=0)` | [preprocessing.py:78-88](../apps/finance/engines/preprocessing.py#L78-L88) | Lấp đủ mọi ngày `0đ`, đặc biệt các ngày cuối đến `reference_date` (CS02). |
| `Decimal` ở biên tiền & số dư ví | [burn_rate_engine.py:44-81](../apps/finance/engines/burn_rate_engine.py#L44-L81), [contracts.py:72-73](../apps/finance/engines/contracts.py#L72-L73) | Tránh sai số chấm động khi trừ hóa đơn chờ; làm tròn đồng nguyên ở đầu ra VNĐ. |
| `HuberRegressor` trên chuỗi **theo ngày** | [burn_rate_engine.py:409-424](../apps/finance/engines/burn_rate_engine.py#L409-L424) | Kháng nhiễu (giảm trọng số ngày mua lớn đột biến); fit trực tiếp trên dữ liệu thật của user (F1, F6). |

---

## 3. Burn-Rate Forecaster (`BurnRateForecaster` — W4.02)

### 3.1. Bài toán
Ước lượng **tốc độ chi tiêu sinh hoạt biến đổi mỗi ngày** của sinh viên trong cửa sổ lịch sử gần nhất (mặc định 30 ngày), từ đó trả lời 3 câu hỏi nghiệp vụ:
1. Sau khi trừ các hóa đơn cố định sắp đến hạn, sinh viên còn **số dư khả dụng** bao nhiêu?
2. Với tốc độ chi điển hình hiện tại, ví sẽ cạn sau **bao nhiêu ngày** (ngày dự báo cụ thể)?
3. Sinh viên nên chi tối đa **bao nhiêu VNĐ/ngày** từ hôm nay đến cuối tháng để không âm ví?

### 3.2. Input và tách khoản cố định
- **Từ Repository**:
  - `current_balance`: tổng số dư các ví (`WalletRepository.get_total_balance`).
  - `fixed_category_ids`: danh mục gắn với `RecurringBill` đang hoạt động (`BudgetRepository.get_fixed_category_ids`).
  - `pending_fixed_bills`: tổng hóa đơn `PENDING` có `due_day >= reference_date.day` (`BudgetRepository.get_pending_fixed_bills_total`).
  - `records`: danh sách giao dịch `EXPENSE` trong `[reference_date - lookback_days + 1, reference_date]`.
- **Chi cố định (`is_fixed`) vs chi biến đổi**:
  - Tiền phòng KTX 450.000đ đóng 1 lần đầu tháng được `split_fixed_variable()` ([preprocessing.py:100](../apps/finance/engines/preprocessing.py#L100)) tách ra trường `fixed_costs_in_window`, **không** trộn vào tốc độ chi biến đổi hằng ngày (CS03 / G7).
  - Hóa đơn cố định sắp tới (`pending_fixed_bills`) được **trừ thẳng** bằng `Decimal` để ra `available_balance = current_balance - pending_fixed_bills`.

### 3.3. Luồng xử lý (Execution)

```text
records ──► validate_transactions (chuyển TZ VN, lọc > 0)
        ──► preprocess (lọc <= reference_date, chọn effective_start = max(earliest, ref - lookback + 1))
        ──► has_enough_data?
              ├─ NO (days_observed < 7 hoặc 0 < active_days < 3, với available_balance > 0)
              │     ──► insufficient_result(): status=INSUFFICIENT_DATA, ngày cạn=None, vẫn trả hạn mức/ngày
              └─ YES
                    ──► split_fixed_variable() ──► fixed_costs_in_window + variable_df
                    ──► to_local_daily_series() (tz_convert -> normalize -> resample('D').sum -> reindex tới ref)
                    ──► Tính 4 phương pháp (mean, ewm, huber, linear) trên chuỗi ngày
                    ──► Áp bảng biên: NON_POSITIVE_BALANCE / ZERO_BURN / beyond_horizon / OK
```

### 3.4. Công thức 4 phương pháp và lý do fit Huber trên chuỗi ngày

Đặt $y_0, y_1, \dots, y_{T-1}$ là chuỗi tổng chi tiêu biến đổi mỗi ngày trong cửa sổ quan sát ($T = \text{days\_observed}$):

1. **`mean_baseline`**: $\hat{b}_{\text{mean}} = \frac{1}{T}\sum_{t=0}^{T-1} y_t$. Dùng mặc định khi $7 \le T < 14$ hoặc làm phương án dự phòng khi Huber cho giá trị âm/NaN.
2. **`ewm_baseline`** (Exponentially Weighted Moving Average, `span=7, adjust=False`):
   $$s_t = \alpha y_t + (1 - \alpha) s_{t-1}, \quad \alpha = \frac{2}{7 + 1} = 0{,}25, \quad \hat{b}_{\text{ewm}} = s_{T-1}$$
3. **`huber_daily_trend`** (**mặc định khi $T \ge 14$**): fit `HuberRegressor` (`epsilon = 1.35`) trên các cặp $(t, y_t)$ với $t \in \{0, \dots, T-1\}$, sau đó dự báo tốc độ chi hiện hành tại $t = T - 1$.
   - **Vì sao fit trên chuỗi theo ngày mà KHÔNG fit trên chuỗi lũy kế?** Một ngày có spike đột biến (ví dụ mua laptop/liên hoan 1.500.000đ) trên chuỗi theo ngày chỉ là **1 điểm ngoại lai** — Huber hạ trọng số điểm đó nên giữ nguyên đường xu hướng ở mức chi sinh hoạt bình thường. Ngược lại, trên **chuỗi lũy kế**, spike đó tạo thành một **bậc thang** dịch toàn bộ mọi điểm từ ngày đó trở về sau lên cao; Huber không thể phân biệt bậc thang với xu hướng thật nên cho kết quả sai lệch nặng (kiểm chứng F6 bên dưới).
4. **`linear_daily_trend`**: hồi quy tuyến tính OLS $\min_{w, c}\sum (y_t - (wt + c))^2$ để đối chiếu với Huber trong backtest.

### 3.5. Ví dụ tính tay đã kiểm chứng

- **Ví dụ 1 — Chi đều (test `test_constant_spend_exact_forecast`)**:
  - Input: 30 ngày mỗi ngày 50.000đ, `current_balance = 1.000.000đ`, `pending_fixed_bills = 0`, `safety_buffer = 0`, `reference_date = 2026-11-10` (tháng 11 có 30 ngày).
  - `daily_burn_rate` = `50.000đ/ngày` (`days_observed = 30`, chọn `huber_daily_trend`).
  - `days_until_exhaustion = floor(1.000.000 / 50.000) = 20 ngày` → `predicted_exhaustion_date = 2026-11-30`.
  - `remaining_days_in_month` (tính cả 10/11) = $30 - 10 + 1 = 21\text{ ngày}$ → `recommended_daily_limit = round(1.000.000 / 21) = 47.619đ/ngày`.
  - `is_burn_rate_critical = (2026-11-30 < 2026-11-30) = False`.
- **Ví dụ 2 — Một ngày chi đột biến 1.500.000đ (F6, test `test_single_spike_huber_robust`)**:
  - Input: 30 ngày × 50.000đ, riêng ngày thứ 16 (`index = 15`) chi thêm 1.500.000đ (tổng 30 ngày = 3.000.000đ).
  - `mean_baseline` = `3.000.000 / 30 = 100.000đ`.
  - `linear_daily_trend` (kéo bởi điểm spike 1,55tr) = `104.839đ`.
  - `huber_daily_trend` (kháng spike) = **`50.000đ`** (sai số 0đ so với mức sinh hoạt nền).

### 3.6. Kết quả Backtest chạy thật (23 ngày ước lượng / 7 ngày kiểm tra)

Lệnh chạy:
```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_burn_rate.py --seed 221
```

Output chạy thật (tái lập 100% qua 2 lần chạy liên tiếp trên [uit_student_expenses_dataset.csv](../data/uit_student_expenses_dataset.csv) tại `reference_date = 2026-11-23`):

| SV | Mean MAE (đ) | EWM MAE (đ) | Huber MAE (đ) | Linear MAE (đ) | Huber MAPE* (%) | Tốt nhất (MAE) |
| :-- | --: | --: | --: | --: | --: | :-- |
| 24520001 | 431,118 | 408,354 | **407,512** | 414,967 | 45.8% | `huber_daily_trend` |
| 24520002 | 33,000 | 31,416 | **27,736** | 29,623 | 47.5% | `huber_daily_trend` |
| 24520003 | 446,652 | 421,112 | **417,698** | 435,248 | 134.7% | `huber_daily_trend` |
| 24520004 | 389,863 | 390,730 | 395,501 | **386,643** | 35.1% | `linear_daily_trend` |
| 24520005 | 418,664 | 403,125 | **400,278** | 414,817 | 68.3% | `huber_daily_trend` |
| 24520006 | **32,074** | 39,891 | 44,380 | 41,351 | 293.4% | `mean_baseline` |
| **Trung bình (6 SV)** | **291,895** | **282,438** | **282,184** | **287,108** | **104.1%** | **`huber_daily_trend`** |

*Ghi chú*: MAPE chỉ tính trên các ngày test có chi tiêu `> 0đ` để tránh chia cho 0; MAE tính trên toàn bộ 7 ngày. Số lần thắng MAE theo phương pháp: `huber_daily_trend`: **4/6 SV**, `mean_baseline`: 1/6 SV, `linear_daily_trend`: 1/6 SV, `ewm_baseline`: 0/6 SV.

**Kết luận chọn phương pháp dựa trên số**: `huber_daily_trend` đạt MAE thấp nhất ở **4/6 sinh viên** và có MAE trung bình (`282.184đ/ngày`) cũng như MAPE trung bình (`104,1%`) tốt nhất trong cả 4 phương pháp. Ngoài ra, trên cửa sổ 30 ngày thực tế của SV `24520001` có chèn 2 spike cuối kỳ (`1.334.000đ` và `1.563.000đ`), `mean_baseline` (`283.733đ`), `linear_daily_trend` (`429.630đ`) và `ewm_baseline` (`567.892đ`) đều bị kéo vọt lên, trong khi `huber_daily_trend` giữ ở mức **`147.870đ/ngày`**. Do đó chọn `huber_daily_trend` làm phương pháp mặc định khi `days_observed >= 14` là có cơ sở định lượng rõ ràng.

### 3.7. Trường hợp biên & Giới hạn

- **Bảng xử lý biên**:

| Điều kiện | `status` | `predicted_exhaustion_date` | `recommended_daily_limit` | Warning |
| :--- | :--- | :--- | :--- | :--- |
| `available_balance <= 0` | `NON_POSITIVE_BALANCE` | `reference_date` | `0` | — |
| `days_observed < 7` hoặc `active_days < 3` | `INSUFFICIENT_DATA` | `null` | `usable_balance / remaining_days` | — |
| `daily_burn_rate <= 0` (chỉ có chi cố định) | `ZERO_BURN` | `null` | `usable_balance / remaining_days` | — |
| `days_until_exhaustion > 365` | `OK` | `null` | bình thường | `beyond_horizon` |
| Huber cho slope âm / NaN | `OK` (rơi về `mean_baseline`) | theo `mean_baseline` | bình thường | `huber_fallback_to_mean` |

- **Giới hạn đã biết**:
  1. *Kiểu chi cách ngày* (F7: 50.000đ / 0đ xen kẽ): `mean_baseline = 25.000đ`, còn `huber_daily_trend = 22.583đ` (thấp hơn ~10% vì cả 50k và 0đ đều cách xa đường tâm).
  2. *Không học được tính mùa vụ* (Q11.2): cửa sổ 30 ngày không dự báo trước các đợt chi đột biến theo mùa như Tết hay đóng học phí đầu kỳ; các khoản biết trước cần khai báo trong `RecurringBill`.
  3. *Phụ thuộc dữ liệu người dùng nhập*: nếu sinh viên không ghi đủ giao dịch hoặc không gắn `RecurringBill` thì khoản cố định vẫn tính chung vào chi biến đổi (Q3.7).

### 3.8. Câu hỏi vấn đáp liên quan
Xem bộ câu hỏi & đáp án có dẫn chứng `file:dòng` tại [m5_question_bank.md](m5_question_bank.md): `Q3.2`, `Q3.3`, `Q3.6`, `Q3.7`, `Q4.1` → `Q4.11`, `Q11.2`.

---

## 4. Spending Anomaly Detector (W4.03 — Pha 3)
`TODO (triển khai ở Pha 3)`

## 5. Financial Health Score (W4.03 — Pha 3)
`TODO (triển khai ở Pha 3)`

## 6. Tổng hợp Case Study (CS01–CS06 xong; CS07–CS15 ở Pha 3–5)

| CS | Tình huống | Kết quả kiểm chứng sau khi sửa (test bảo vệ) |
| :-: | :--- | :--- |
| CS01 | Chỉ 1 giao dịch 40.000đ đã dự báo ngày cạn ví | `status=INSUFFICIENT_DATA`, `predicted_exhaustion_date=None`, vẫn trả `recommended_daily_limit` ([test_burn_rate.py:264](../tests/engines/test_burn_rate.py#L264)) |
| CS02 | Chi 15 ngày đầu 60k/ngày, 15 ngày cuối không chi | `reindex` kéo tới `reference_date` → `days_observed=30`, `mean_baseline=30.000đ` ([test_burn_rate.py:91](../tests/engines/test_burn_rate.py#L91)) |
| CS03 | Tiền phòng KTX 450.000đ ngày 3 + hóa đơn chờ | Tách `fixed_costs_in_window=450.000`, burn giữ nguyên `50.000đ`; hóa đơn chờ trừ vào `available_balance` ([test_burn_rate.py:108-151](../tests/engines/test_burn_rate.py#L108-L151)) |
| CS04 | Số dư `0`/âm, không chi biến đổi, cạn > 365 ngày | Đúng `NON_POSITIVE_BALANCE`, `ZERO_BURN`, `beyond_horizon` ([test_burn_rate.py:194-298](../tests/engines/test_burn_rate.py#L194-L298)) |
| CS05 | Giao dịch `2026-11-04T23:30:00Z` (06:30 sáng VN 05/11) | Gom vào ngày `2026-11-05` (`daily_variable=50.000`), `2026-11-04` bằng `0` ([test_burn_rate.py:300](../tests/engines/test_burn_rate.py#L300)) |
| CS06 | 30 × 50k + spike 1.500.000đ ngày 16 | `huber_daily_trend=50.000đ`, `linear=104.839đ`, `mean=100.000đ` ([test_burn_rate.py:153](../tests/engines/test_burn_rate.py#L153)) |
| CS07–CS15 | Anomaly, Health Score, Scan, IDOR, Export | `TODO (Pha 3–5)` |
