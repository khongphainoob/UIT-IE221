# Đặc Tả Yêu Cầu Chức Năng (Functional Requirements) & Phạm Vi Đề Tài Tinh Gọn (SRS - Đồ Án IE221)

Tài liệu này định nghĩa **Phạm vi Giới hạn Đề tài**, **2 Tác nhân (Actors)** và **5 Phân hệ Chức năng** theo hướng **gọn gàng ở phần CRUD cơ bản nhưng nổi bật ở Module Phân tích & Dự báo chi tiêu (Analytics Engine)**. Mọi thuật toán phân tích được chọn theo 3 tiêu chí: **demo được bằng dữ liệu thật, tính tay được trên giấy và giải thích được bằng 1–2 câu**.

> **Phiên bản 2.1 (05/12/2026) — Thêm 1 mô hình ML được kiểm chứng:** Giữ nguyên nguyên tắc v2.0 (không Deep Learning, không mô hình thiếu dữ liệu nhãn), nhưng bổ sung **`RandomForestClassifier` huấn luyện trên dữ liệu ngân hàng thật có nhãn Berka PKDD'99** (682 khoản vay, 76 vỡ nợ). Mô hình thắng LogisticRegression và luật 1 ngưỡng qua kiểm chứng chéo 5×10 (ROC-AUC `0,807` so với `0,741` và `0,672`), có script huấn luyện tái lập, manifest sha256 và được nạp qua Singleton `MLModelRegistry`. Kết quả chỉ là **tín hiệu tham khảo** đặt cạnh Health Score (thuộc `FR-20`, không thêm FR mới). Chi tiết: [ml_risk_berka_model_card.md](ml_risk_berka_model_card.md).
>
> **Phiên bản 2.0 (05/12/2026) — Điều chỉnh phạm vi:** Bỏ hoàn toàn Deep Learning (`MLPClassifier`), `RandomForestClassifier`, `IsolationForest` và Singleton `MLModelRegistry` nạp file `.joblib`. Lý do: nhóm không có tập dữ liệu có nhãn thật và script huấn luyện để chứng minh độ chính xác, nên các mô hình này không trả lời được câu hỏi "model đúng bao nhiêu %?". Thay bằng các phương pháp thống kê minh bạch đã được backtest/đối chiếu trên bộ dữ liệu seed (xem [analytics_engine_explained.md](analytics_engine_explained.md)).

---

## 1. Giới Hạn Phạm Vi Đề Tài (Scope Boundary — Tập Trung Vào Core Backend & Analytics Engine)

Để đồ án không bị dàn trải sang các phần râu ria ngoài môn học mà tập trung sâu vào **Kiến trúc MVT mở rộng + Phân tích dữ liệu chi tiêu bằng Pandas/Scikit-learn**:

| Hạng mục | Phạm vi Đồ án THỰC HIỆN (Điểm nhấn lấy 9.5 - 10 điểm) | Phạm vi Đồ án GIỚI HẠN LẠI (Không ôm đồm phần râu ria) |
| :--- | :--- | :--- |
| **1. Nghiệp vụ Ví & Tiền tệ** | Quản lý số dư đa ví (Tiền mặt, MoMo, Ngân hàng) và chuyển tiền nội bộ nguyên tử (`@transaction.atomic` + `select_for_update()`). | **Không** tích hợp cổng thanh toán ngân hàng thật hay quét QR thật; chỉ sử dụng 1 đơn vị tiền tệ chuẩn là `VNĐ`. |
| **2. Giao dịch & Hóa đơn KTX** | Ghi nhận thu/chi, tự động đồng bộ hạn mức ngân sách tháng và kích hoạt thanh toán hóa đơn cố định KTX qua API `/pay/`. | **Không** dựng hệ thống Message Queue / Cronjob chạy ngầm phức tạp (thanh toán được kích hoạt trực tiếp qua REST API). |
| **3. Phân tích & Dự báo chi tiêu (Analytics Engine)** | **CÓ 3 bài toán phân tích, độ phức tạp vừa phải, dễ demo & giải thích**:<br>1. **Burn-Rate Forecaster**: Pandas Time-Series (`resample('D').sum()`) + hồi quy kháng nhiễu `HuberRegressor` (Scikit-learn) fit trực tiếp trên chuỗi chi tiêu theo ngày của chính sinh viên → dự báo ngày cạn ví và hạn mức chi an toàn mỗi ngày.<br>2. **Spending Anomaly Detector**: Robust (Modified) Z-Score `M >= 3.5` kết hợp rào Tukey IQR (`Q3 + 1.5·IQR`) theo từng danh mục, ngưỡng sàn `100.000đ` → phát hiện khoản chi đột biến kèm câu giải thích tiếng Việt.<br>3. **Financial Health Scorer**: Điểm sức khỏe tài chính `0–100` tổng hợp từ 5 thành phần có trọng số cố định (30/30/20/10/10), ánh xạ sang `SAFE` / `WARNING` / `HIGH_RISK_BROKE` và chọn `SavingStrategy` (**Strategy Pattern**).<br>4. **ML Risk Classifier (tham khảo)**: `RandomForestClassifier` train offline trên dữ liệu thật có nhãn Berka, nạp 1 lần qua `MLModelRegistry` (Singleton) và trả xác suất khó khăn tài chính từ 9 đặc trưng tỷ lệ của 60 ngày dòng tiền. | **Không** dùng Deep Learning / mạng nơ-ron, `IsolationForest` hay bất kỳ mô hình `.joblib` nào **thiếu** dữ liệu nhãn thật + script huấn luyện + số đo kiểm chứng. Ba bài toán 1–3 chạy trực tiếp trên dữ liệu của từng sinh viên tại thời điểm gọi API (vài mili-giây, không cần GPU). |
| **4. Giao diện** | Hệ thống **Backend RESTful API** tài liệu hóa trên Swagger UI (`/api/schema/swagger/`) + 1 trang Dashboard trực quan (`/dashboard/`). | **Không** làm ứng dụng Mobile hay SPA Frontend tách rời. |

---

## 2. Phân Định 2 Tác Nhân Hệ Thống (Actors)

1. **Sinh viên UIT (`STUDENT`)**: Đăng ký bằng email trường (`@gm.uit.edu.vn` / `@uit.edu.vn`), quản lý ví, danh mục, giao dịch thu/chi, hóa đơn KTX, ngân sách tháng, nhận cảnh báo tự động, xem phân tích & dự báo chi tiêu (ngày cạn ví, giao dịch bất thường, điểm sức khỏe tài chính) và xuất báo cáo CSV/Excel.
2. **Quản trị viên (`ADMIN`)**: Xem thống kê toàn hệ thống và khóa/mở khóa (`is_active`) tài khoản sinh viên.

---

## 3. Danh Mục 5 Phân Hệ - 22 Chức Năng Tinh Gọn (`FR-01` $\rightarrow$ `FR-22`)

### Phân hệ 1: Xác thực & Quản trị Người dùng (`Module 1: auth_iam` — 4 Chức năng / 8 APIs)
- **`FR-01` — Đăng ký tài khoản sinh viên UIT** (`POST /api/v1/auth/register/`): Kiểm tra Regex email UIT, băm mật khẩu và khởi tạo tài khoản `STUDENT`.
- **`FR-02` — Đăng nhập & Làm mới JWT Token** (`POST /api/v1/auth/login/`, `POST /api/v1/auth/token/refresh/`): Cấp phát cặp `access` và `refresh` token.
- **`FR-03` — Quản lý hồ sơ, trợ cấp tháng & khu KTX** (`GET, PATCH /api/v1/users/me/`, `PATCH /api/v1/users/me/allowance/`): Xem và cập nhật hạn mức trợ cấp tháng (`monthly_income_limit`) và khu vực ở (`dorm_area`).
- **`FR-04` — Admin thống kê & Khóa/Mở tài khoản** (`GET /api/v1/admin/users/`, `PATCH /api/v1/admin/users/{id}/toggle-status/`): Phân quyền `IsAdmin`.

### Phân hệ 2: Quản lý Ví tiền & Danh mục (`Module 2: wallet_mgmt` — 4 Chức năng / 10 APIs)
- **`FR-05` — Tạo, xem & cập nhật Ví tiền** (`GET, POST /api/v1/wallets/`, `GET, PUT /api/v1/wallets/{id}/`): Quản lý ví Tiền mặt, MoMo, Ngân hàng (`balance >= 0`).
- **`FR-06` — Xóa mềm Ví tiền** (`DELETE /api/v1/wallets/{id}/`): Đặt `is_deleted = True` bảo toàn lịch sử giao dịch.
- **`FR-07` — Chuyển tiền nội bộ nguyên tử giữa 2 ví** (`POST /api/v1/wallets/transfer/`): Khấu trừ ví nguồn, cộng ví đích và ghi biên lai `TRANSFER` trong `@transaction.atomic`.
- **`FR-08` — Quản lý Danh mục Thu/Chi & Thiết yếu** (`GET, POST /api/v1/categories/`, `PUT, DELETE /api/v1/categories/{id}/`): Phân loại khoản thu/chi và gắn cờ `is_essential`.

### Phân hệ 3: Giao dịch Thu/Chi & Hóa đơn Định kỳ KTX (`Module 3: transaction` — 5 Chức năng / 9 APIs)
- **`FR-09` — Ghi nhận Thu/Chi & Chấm điểm AI Anomaly thời gian thực** (`POST /api/v1/transactions/`): Khóa dòng ví, trừ/cộng số dư, gọi `AnomalyDetectionEngine` gắn cờ `is_anomaly`, đồng bộ `MonthlyBudget` và sinh cảnh báo.
- **`FR-10` — Sửa giao dịch & Bù trừ số dư ví** (`PUT /api/v1/transactions/{id}/`): Tự động tính chênh lệch và cập nhật lại số dư ví. Giao dịch `TRANSFER` không cho sửa số tiền (HTTP 400).
- **`FR-11` — Xóa mềm giao dịch & Hoàn tiền tự động** (`DELETE /api/v1/transactions/{id}/`): Xóa mềm giao dịch và hoàn lại tiền vào ví. Giao dịch `TRANSFER` không cho xóa (HTTP 400); muốn hoàn tiền thì chuyển ngược lại.
- **`FR-12` — Tra cứu & Lọc giao dịch đa tiêu chí** (`GET /api/v1/transactions/`): Lọc theo ngày, danh mục, khoảng tiền, cờ bất thường `is_anomaly` và từ khóa.
- **`FR-13` — Quản lý & Thanh toán Hóa đơn định kỳ KTX** (`GET, POST /api/v1/recurring-bills/`, `PUT, DELETE /api/v1/recurring-bills/{id}/`, `POST /api/v1/recurring-bills/{id}/pay/`): Quản lý tiền phòng KTX, điện nước, 4G và bấm thanh toán tự động trừ ví.

### Phân hệ 4: Ngân sách Tháng & Cảnh báo Tự động (`Module 4: budget_alert` — 4 Chức năng / 7 APIs)
- **`FR-14` — Thiết lập & Điều chỉnh ngân sách tháng** (`POST /api/v1/budgets/`, `PUT, DELETE /api/v1/budgets/{id}/`): Đặt hạn mức chi tiêu theo tháng/danh mục.
- **`FR-15` — Sao chép ngân sách tháng trước** (`POST /api/v1/budgets/clone-previous/`): Tự động chép hạn mức tháng trước sang tháng hiện tại.
- **`FR-16` — Theo dõi tiến độ & Cảnh báo ngưỡng 80% / 100%** (`GET /api/v1/budgets/`): Tính `%` đã tiêu và tự động tạo cảnh báo `WARNING_80` hoặc `CRITICAL`.
- **`FR-17` — Xem hộp thư cảnh báo & Đánh dấu đã đọc** (`GET /api/v1/alerts/`, `PATCH /api/v1/alerts/{id}/read/`).

### Phân hệ 5: Phân tích & Dự báo Chi tiêu (`Module 5: analytics_engine` — 5 Chức năng / 7 APIs)
Toàn bộ engine nằm trong `apps/finance/engines/`, là **Python thuần** (không import Django/DRF), kế thừa `BaseFinancialAnalyzer` (**Template Method Pattern**: `validate → preprocess → has_enough_data → analyze`). Khi dữ liệu không đủ, engine trả `status = INSUFFICIENT_DATA` thay vì dự báo bừa.

- **`FR-18` — Dự báo tốc độ đốt tiền & Ngày cạn ví (`BurnRateForecaster`)** (`GET /api/v1/analytics/burn-rate/`):
  - Lấy chi tiêu biến đổi trong 30 ngày gần nhất (tách riêng khoản cố định như tiền phòng KTX), gom theo ngày bằng Pandas `.resample('D').sum()`.
  - Khi có `>= 14` ngày dữ liệu: fit `HuberRegressor` trên chuỗi chi theo ngày (kháng nhiễu các ngày chi đột biến); ít hơn thì dùng trung bình (`mean_baseline`).
  - Trả `daily_burn_rate`, `days_until_exhaustion`, `predicted_exhaustion_date` (ngày ví về 0đ) và hạn mức chi an toàn mỗi ngày tới cuối tháng.
- **`FR-19` — Phát hiện giao dịch bất thường (`SpendingAnomalyDetector`)** (`GET /api/v1/analytics/anomalies/` chỉ đọc, `POST /api/v1/analytics/anomalies/scan/` quét & lưu cảnh báo idempotent; tự chấm ngay khi tạo giao dịch ở `FR-09`):
  - So sánh mỗi khoản chi với các khoản cùng danh mục (`>= 8` mẫu), nếu không đủ thì so với toàn bộ chi biến đổi của sinh viên (`>= 20` mẫu).
  - Gắn cờ khi **đồng thời**: Modified Z-Score `M = 0,6745·(x − median)/MAD >= 3,5`, `x > Q3 + 1,5·IQR` và `x >= 100.000đ`; kèm câu giải thích tiếng Việt (số tiền, trung vị, ngưỡng).
- **`FR-20` — Chấm điểm Sức khỏe Tài chính (`FinancialHealthScorer`)** (`GET /api/v1/analytics/financial-health/`):
  - Điểm `0–100` theo tháng = tổng có trọng số của 5 thành phần: tiến độ ngân sách `30%`, số ngày trụ được của ví `30%`, tỷ lệ chi thiết yếu `20%`, tỷ lệ giao dịch bất thường `10%`, dòng tiền thu–chi `10%`. Thành phần nào thiếu dữ liệu sẽ bị loại và chuẩn hóa lại trọng số.
  - Phân loại `>= 75 SAFE`, `50–74 WARNING`, `< 50 HIGH_RISK_BROKE` và chọn chiến lược tiết kiệm `SavingStrategy` (**Strategy Pattern**: `BalancedEarlyMonthStrategy` / `EmergencyEndOfMonthStrategy`).
  - **Tín hiệu ML tham khảo (`MLRiskClassifier`, v2.1)** (`GET /api/v1/analytics/ml-risk/`): `RandomForestClassifier` train trên Berka trả `risk_probability`, `risk_level` (ngưỡng chọn trên dự đoán out-of-fold: `>= 0,354 HIGH_RISK_BROKE`, `>= 0,150 WARNING`), 9 đặc trưng, tối đa 3 lý do và `disclaimer`. Cần `>= 30` ngày lịch sử có khoản thu, nếu không trả `INSUFFICIENT_DATA`; thiếu file model trả `503 model_unavailable`.
- **`FR-21` — Thống kê tỷ trọng Thiết yếu vs Không thiết yếu & Web Dashboard** (`GET /api/v1/analytics/spending-structure/`, `GET /dashboard/`): Pandas `groupby` / `pivot_table` theo danh mục và theo tuần.
- **`FR-22` — Xuất báo cáo CSV / Excel đa hình (`BaseReportExporter`)** (`GET /api/v1/analytics/export/?export_format=csv|xlsx`): Áp dụng **Strategy Pattern** qua `CSVReportExporter` và `ExcelReportExporter`, có chống CSV/Formula Injection.

> Các đường dẫn cũ `burn-rate-forecast/`, `cashflow-forecast/`, `detect-anomalies/` vẫn hoạt động như **alias tương thích ngược** (đánh dấu deprecated trên Swagger).
