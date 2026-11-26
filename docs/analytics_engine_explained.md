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

## 4. Spending Anomaly Detector (`SpendingAnomalyDetector` — W4.03)

### 4.1. Bài toán & Hạn chế của phiên bản cũ
Phát hiện các khoản chi tiêu biến đổi tăng đột biến để cảnh báo sớm cho sinh viên, kèm lý do dễ hiểu (đại lượng so sánh, ngưỡng vượt). Phiên bản cũ mắc 3 lỗi nghiêm trọng:
- Dùng `IsolationForest` 1 chiều không đóng góp thêm thông tin ngoài IQR và gắn cờ cả khoản `5.000đ` (F2/G2).
- So sánh chung toàn bộ danh mục khiến học phí hay phụ kiện công nghệ bị gắn cờ oan khi đứng cạnh tiền cơm `39.000đ` (G8).
- Dùng mean/std cổ điển với `ddof=0`: vừa bị hiện tượng *masking (che lấp)* khi có nhiều khoản bất thường (F8), vừa bị chặn trên `|z| <= sqrt(n - 1)` nên mọi nhóm `n <= 7` không bao giờ chạm ngưỡng `2.5` (F5).

### 4.2. Nhóm so sánh & Luồng xử lý (vector hóa hoàn toàn)

```text
records ──► validate_transactions ──► preprocess (lọc <= ref, tách bỏ is_fixed)
        ──► Phân cấp nhóm bằng groupby().transform("count"):
              ├─ n_category >= 8      ──► comparison_group = "category"
              ├─ ngược lại n_user>=20 ──► comparison_group = "user_all"
              └─ ít hơn nữa           ──► INSUFFICIENT_DATA (không gắn cờ)
        ──► Vector hóa median, MAD, Q1, Q3, upper_fence = Q3 + 1.5 * IQR
        ──► Luật gắn cờ (chỉ đuôi trên):
              ├─ MAD > 0:  M >= 3.5  AND  x > upper_fence  AND  x >= 100.000đ
              └─ MAD == 0: x > upper_fence  AND  x >= 3 * median  AND  x >= 100.000đ (+ mad_zero_fallback)
        ──► Sinh câu reason tiếng Việt + sắp xếp (transaction_date, id)
```

### 4.3. Công thức thống kê & Ví dụ tính tay
- **Modified Z-Score** (Iglewicz & Hoaglin, 1993):
  $$M_i = \frac{0{,}6745 \cdot (x_i - \text{median})}{\text{MAD}}, \qquad \text{MAD} = \text{median}(|x_j - \text{median}|)$$
  Hằng `0,6745` là phân vị `75%` của phân phối chuẩn tắc, giúp `MAD / 0,6745` tương đương độ lệch chuẩn `sigma` khi dữ liệu chuẩn; ngưỡng `3,5` chuẩn hóa khả năng bắt ngoại lai kể cả khi nhiều outlier xuất hiện cùng lúc.
- **Ví dụ F8 (chống masking, test `test_masking_three_outliers_still_flagged`)**:
  - 14 khoản cơm `[35..48k]` + 3 khoản bất thường `[900k, 950k, 1.000k]`:
  - `median = 43.000đ`, `MAD = 4.000đ`, `Q3 = 48.000đ`, `Q1 = 39.000đ`, `upper_fence = 59.000đ`.
  - Z-score cổ điển (`ddof=0`) của 3 khoản trên chỉ đạt `2,01 / 2,16 / 2,30` (đều `< 2,5`, lọt hết).
  - Robust Z đạt `144,5 / 152,9 / 161,4` và đều `> 59.000đ`, `>= 100.000đ` → **bắt trọn cả 3**.

### 4.4. Kết quả chạy thật trên 6 SV seed (18 nhãn `INTENTIONAL_ANOMALY`)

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

`Precision = 0.9000 (18/20)`, `Recall = 1.0000 (18/18)`, `F1 = 0.9474`.
- **Phân tích 2 cờ sai (False Positives)**:
  1. `[24520005]` `117.000đ` danh mục `Giao lưu, CLB & Sự kiện UIT` (median `75.000đ`, rào IQR `106.000đ`, `M=4.05`): nằm sát biên trên `min_amount = 100.000đ`.
  2. `[24520006]` `104.000đ` danh mục có `< 8` mẫu nên rơi về `user_all` (median `36.000đ`, rào IQR `81.000đ`, `M=4.17`).
- **Giới hạn**: chưa xét thời điểm giao dịch (đêm khuya) hay tần suất liên tiếp nhiều lần trong ngày; danh mục `< 8` mẫu phải so với mặt bằng chung `user_all`.

---

## 5. Financial Health Score (`FinancialHealthScorer` — W4.03)

### 5.1. Thiết kế 5 thành phần (tính riêng tháng của `reference_date`)
Khắc phục lỗi G3 (code cũ cộng 60 ngày chi `17.688.000đ` chia cho ngân sách 1 tháng `4.500.000đ` ra `3,93`), `FinancialHealthScorer` chỉ lọc giao dịch trong tháng của `reference_date` và nhận `days_until_exhaustion` từ `BurnRateForecaster` thông qua `AnalyticsService`:

| Thành phần | Trọng số | Công thức quy đổi 0..100 | Khi thiếu dữ liệu |
| :--- | :-: | :--- | :--- |
| `budget_pace` | 30% | `pace = spent_mtd / (budget * day / days_in_month)`; `<= 1 -> 100`, tuyến tính về `0` tại `pace = 2` | Loại + chuẩn hóa lại trọng số, ghi warning `missing_monthly_budget` |
| `runway` | 30% | `min(days_until_exhaustion / remaining_days, 1) * 100`; `NON_POSITIVE_BALANCE -> 0` | Loại + chuẩn hóa lại, ghi `missing_runway_forecast` |
| `essential_mix` | 20% | `<= 30%` không thiết yếu -> `100`, tuyến tính về `0` tại `>= 70%` | Loại + chuẩn hóa lại khi chưa có chi tháng |
| `anomaly_rate` | 10% | `100 * (1 - min(anomaly_rate / 0.10, 1))` | Loại + chuẩn hóa lại khi chưa có chi tháng |
| `cashflow` | 10% | `(income_mtd - spent_mtd) / income_mtd` kẹp `[-1, 0.2]` ánh xạ tuyến tính `0..100` | Loại + chuẩn hóa lại, ghi `missing_monthly_income` |

- **Dải phân loại (D2)**: `>= 75 -> SAFE` (dùng `BalancedEarlyMonthStrategy`), `50–74 -> WARNING`, `< 50 -> HIGH_RISK_BROKE` (hai mức sau dùng `EmergencyEndOfMonthStrategy` siết hạn mức còn `0.75x`).
- **Số liệu chạy thật SV `24520001` (`reference_date = 2026-11-23`)**: `budget_pace = 0.0` (chi MTD 8.693.000đ vì chứa các khoản anomaly cuối tháng vượt hạn mức 4.500.000đ), `runway = 100.0`, `essential_mix = 22.15`, `anomaly_rate = 61.54`, `cashflow = 39.58` → Tổng điểm **`45/100` (`HIGH_RISK_BROKE`)**.
- **Giới hạn**: trọng số `30/30/20/10/10` là heuristic chuyên gia (Q6.4), minh bạch qua `components` breakdown nhưng không tự học từ dữ liệu lịch sử.

---

## 6. Tổng hợp Case Study (CS01–CS12 xong; CS13–CS15 ở Pha 4)

| CS | Tình huống | Kết quả kiểm chứng sau khi sửa (test bảo vệ) |
| :-: | :--- | :--- |
| CS01 | Chỉ 1 giao dịch 40.000đ đã dự báo ngày cạn ví | `status=INSUFFICIENT_DATA`, `predicted_exhaustion_date=None`, vẫn trả `recommended_daily_limit` ([test_burn_rate.py:264](../tests/engines/test_burn_rate.py#L264)) |
| CS02 | Chi 15 ngày đầu 60k/ngày, 15 ngày cuối không chi | `reindex` kéo tới `reference_date` → `days_observed=30`, `mean_baseline=30.000đ` ([test_burn_rate.py:91](../tests/engines/test_burn_rate.py#L91)) |
| CS03 | Tiền phòng KTX 450.000đ ngày 3 + hóa đơn chờ | Tách `fixed_costs_in_window=450.000`, burn giữ nguyên `50.000đ`; hóa đơn chờ trừ vào `available_balance` ([test_burn_rate.py:108-151](../tests/engines/test_burn_rate.py#L108-L151)) |
| CS04 | Số dư `0`/âm, không chi biến đổi, cạn > 365 ngày | Đúng `NON_POSITIVE_BALANCE`, `ZERO_BURN`, `beyond_horizon` ([test_burn_rate.py:194-298](../tests/engines/test_burn_rate.py#L194-L298)) |
| CS05 | Giao dịch `2026-11-04T23:30:00Z` (06:30 sáng VN 05/11) | Gom vào ngày `2026-11-05` (`daily_variable=50.000`), `2026-11-04` bằng `0` ([test_burn_rate.py:300](../tests/engines/test_burn_rate.py#L300)) |
| CS06 | 30 × 50k + spike 1.500.000đ ngày 16 | `huber_daily_trend=50.000đ`, `linear=104.839đ`, `mean=100.000đ` ([test_burn_rate.py:153](../tests/engines/test_burn_rate.py#L153)) |
| CS07 | 14 khoản 35–48k + 3 khoản 900k/950k/1tr (z thường < 2,5) | Robust M = `144.5 / 152.9 / 161.4`, rào IQR `59.000đ` → bắt cả 3; nhóm n <= 7 trả `INSUFFICIENT_DATA` ([test_anomaly_detector.py:69-133](../tests/engines/test_anomaly_detector.py#L69-L133)) |
| CS08 | 15 bữa cơm cố định 40.000đ (MAD = 0) + khoản 200.000đ | Kích hoạt luật dự phòng `x > 40k AND x >= 3*40k AND x >= 100k`, ghi warning `mad_zero_fallback` ([test_anomaly_detector.py:135](../tests/engines/test_anomaly_detector.py#L135)) |
| CS09 | Học phí ~800k đứng cạnh tiền cơm ~40k | Nhóm so sánh theo danh mục giúp giao dịch 1.050.000đ học phí không bị gắn cờ oan ([test_anomaly_detector.py:91](../tests/engines/test_anomaly_detector.py#L91)) |
| CS10 | IsolationForest 1 chiều gắn cờ khoản 5.000đ | Gỡ IF 1 chiều, đặt ngưỡng sàn `100.000đ` + chỉ xét đuôi trên ([test_anomaly_detector.py:170](../tests/engines/test_anomaly_detector.py#L170)) |
| CS11 | Tháng trước chi lớn nhưng tháng này chi tiết kiệm | `FinancialHealthScorer` lọc đúng tháng của `reference_date` (`budget_pace = 100.0`) ([test_health_score.py:101](../tests/engines/test_health_score.py#L101)) |
| CS12 | Gọi POST quét anomaly 2 lần liên tiếp | `scan_anomalies` idempotent: lần 2 `newly_flagged = []`, tổng alert vẫn giữ `1` ([test_analytics_engine.py:69](../tests/test_analytics_engine.py#L69)) |
| CS13 | User A gửi `?user_id=<uuid của B>` để xem trộm 6 API analytics | Serializer không khai trường `user_id`; Service chỉ lấy `request.user.id`; Repository bắt buộc `user_id` keyword-only → không rò rỉ bất kỳ ID/ghi chú nào của B ([test_analytics_api.py:129](../tests/test_analytics_api.py#L129)) |
| CS14 | Ghi chú chứa `=HYPERLINK("http://evil.example","Click")` khi xuất CSV/Excel | `sanitize_spreadsheet_cell` chèn `'` thành `'=HYPERLINK(...)` trong cả CSV (`utf-8-sig`) và Excel 2 sheet `GiaoDich`/`TongHop`; header dùng ASCII + RFC 5987 `filename*` ([test_analytics_api.py:253](../tests/test_analytics_api.py#L253), [test_exporters.py:42](../tests/engines/test_exporters.py#L42)) |
| CS15 | Cô lập Engine khỏi Django và kiểm chứng truy vấn không N+1 | Engine thuần Python 0 import Django (`test_engine_isolation.py`); API `burn-rate` chạy tối đa 5 SQL query kể cả JWT auth ([test_analytics_api.py:241](../tests/test_analytics_api.py#L241)) |
