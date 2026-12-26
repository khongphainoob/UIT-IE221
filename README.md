# XÂY DỰNG HỆ THỐNG BACKEND RESTFUL API QUẢN LÝ VÀ PHÂN TÍCH DỰ BÁO CHI TIÊU SINH VIÊN

> **Môn học**: IE221 - Kỹ thuật lập trình Python (Trường Đại học Công nghệ Thông tin - ĐHQG TP.HCM)  
> **Cơ sở áp dụng**: Django Framework, Django REST Framework, Mô hình MVT kết hợp Service-Repository Pattern, PostgreSQL Server, Pandas, Scikit-learn  
> **GitHub Repository**: https://github.com/khongphainoob/UIT-IE221.git

---

## 1. Giới thiệu đồ án

Đề tài tập trung xây dựng hệ thống Backend RESTful API phục vụ quản lý ngân sách, theo dõi dòng tiền và phân tích dự báo chi tiêu cá nhân dành cho sinh viên, bao gồm các nghiệp vụ từ thiết lập hạn mức theo danh mục, ghi nhận giao dịch thu chi, quản lý hóa đơn định kỳ tại ký túc xá đến cảnh báo vượt ngưỡng tài chính. Để giải quyết bài toán, nhóm sử dụng ngôn ngữ Python với nền tảng Django và Django REST Framework, nâng cấp kiến trúc MVT truyền thống bằng mô hình phân tầng Service-Repository kết hợp nguyên lý lập trình hướng đối tượng (OOP), hệ quản trị cơ sở dữ liệu quan hệ máy chủ PostgreSQL và thư viện Pandas, Scikit-learn để xử lý chuỗi thời gian. Kết quả thực hiện, nhóm đã hoàn thiện hệ thống gồm 7 bảng cơ sở dữ liệu (4 bảng đạt 3NF, 3 bảng giữ `user_id` có chủ đích nên ở mức 2NF), 22 chức năng nghiệp vụ phân quyền cho 2 nhóm người dùng (Admin và Sinh viên) cùng 41 RESTful APIs được tài liệu hóa trên Swagger UI và kiểm thử tự động bằng Pytest.

Trong đề tài này, chúng tôi tự phân tích yêu cầu, thiết kế sơ đồ lớp (Class Diagram), lược đồ cơ sở dữ liệu và trực tiếp phát triển toàn bộ mã nguồn xử lý nghiệp vụ dựa trên kiến thức môn Kỹ thuật lập trình Python mà không sao chép từ bất kỳ đồ án hay dự án mẫu có sẵn nào. Các thư viện mã nguồn mở của Python bao gồm Django, Django REST Framework, Pandas và Scikit-learn được sử dụng đúng theo tài liệu hướng dẫn chính thức được trích dẫn tại mục Tài liệu tham khảo [1], [2].

---

## 2. Kiến trúc Kỹ thuật: Chuẩn Mô hình MVT Kết hợp Mở rộng Module

- **M - Model & Domain Layer (`models/`, `repositories/`, `services/`, `engines/`)**:
  - `models/`: Định nghĩa 7 bảng CSDL kế thừa từ `BaseModel` (`TimeStampedSoftDeleteModel`).
  - `repositories/`: Đóng gói các câu lệnh truy vấn ORM (`select_related`, `select_for_update`, `aggregate`).
  - `services/`: Xử lý nghiệp vụ giao dịch thu/chi, chuyển tiền nội bộ, kiểm tra hạn mức ngân sách và bảo toàn ACID bằng `@transaction.atomic`.
  - `engines/`: Module Python thuần (không import Django) chuyển dữ liệu sang Pandas DataFrame để chạy 3 bài toán phân tích (`BurnRateForecaster`, `SpendingAnomalyDetector`, `FinancialHealthScorer`) kế thừa `BaseFinancialAnalyzer` (Template Method Pattern).
- **V - View Layer (`views/`, `urls.py`)**:
  - Tiếp nhận HTTP Request từ bộ định tuyến URL, kiểm tra quyền truy cập RBAC (`IsAdmin`, `IsStudentOwner`), ủy quyền cho tầng `Service`/`Engine` và trả kết quả.
- **T - Template & Representation Layer (`templates/`, `serializers/`)**:
  - `templates/finance/dashboard.html`: Trang HTML hiển thị số dư, tốc độ chi, ngày dự kiến cạn ví, điểm sức khỏe và khuyến nghị.
  - `serializers/`: Định dạng cấu trúc JSON chuẩn trả về cho 41 RESTful APIs.

### Cấu trúc Thư mục Dự án (Phẳng & Chuẩn Git Root)
```text
UIT-IE221/ (Thư mục gốc ĐỒ ÁN)
├── .github/
│   ├── copilot-instructions.md     # Quy chuẩn Coding Conventions & Architecture Guardrails
│   ├── PULL_REQUEST_TEMPLATE.md    # Mẫu tạo Pull Request nghiệm thu task
│   └── ISSUE_TEMPLATE/
│       └── feature_task.md         # Mẫu giao Task phát triển tính năng/API
├── .agents/
│   └── skills/
│       ├── ie221-project-conventions/SKILL.md       # Quy ước kiến trúc phân tầng
│       └── ie221-feature-workflow-git-testing/SKILL.md # Skill SOP từ Pull, Branch, Code, Test đến Đóng Task
├── Dockerfile                      # Đóng gói container Django REST API
├── docker-compose.yml              # Khởi động PostgreSQL 16 (cổng 5433) & Backend API (cổng 8000)
├── manage.py
├── pytest.ini
├── requirements.txt
├── .env                            # Cấu hình kết nối PostgreSQL 16 (student_expense_db)
├── config/                         # Cấu hình dự án (settings.py, urls.py, wsgi.py, asgi.py)
├── core/                           # Tầng cơ sở (models.py, repositories.py, exceptions.py, permissions.py)
├── apps/
│   └── finance/
│       ├── models/                 # [M] 7 bảng CSDL
│       ├── repositories/           # [M] Data Access Layer (WalletRepo, TransactionRepo, BudgetRepo)
│       ├── services/               # [M] Business Logic Layer (@transaction.atomic)
│       ├── engines/                # [M] Analytics Engine Python thuần (Template Method & Strategy Pattern)
│       │   ├── base_analyzer.py        # BaseFinancialAnalyzer(ABC) - Template Method
│       │   ├── burn_rate_engine.py     # BurnRateForecaster: resample('D') + HuberRegressor
│       │   ├── anomaly_engine.py       # SpendingAnomalyDetector: Robust Z-Score + IQR theo danh mục
│       │   ├── health_score.py         # FinancialHealthScorer: điểm 0-100 từ 5 thành phần
│       │   ├── risk_features.py        # 9 đặc trưng tỷ lệ dùng chung cho train Berka & serving
│       │   ├── ml_risk.py              # MLRiskClassifier: RandomForest (tham khảo)
│       │   ├── model_registry.py       # MLModelRegistry (Singleton) nạp file .joblib 1 lần/process
│       │   ├── risk_classifier.py      # SavingStrategy (Strategy Pattern)
│       │   └── exporters.py            # CSVReportExporter & ExcelReportExporter
│       ├── serializers/            # [T] DRF Serializers (Template JSON)
│       ├── templates/finance/      # [T] HTML Dashboard (dashboard.html)
│       ├── views/                  # [V] APIView cho 41 API & TemplateView cho dashboard
│       └── management/commands/seed_data.py # Seed 200 giao dịch mẫu trong 60 ngày
├── artifacts/                      # risk_rf_berka.joblib + manifest (sha256, số đo CV, ngưỡng)
├── scripts/research/               # Notebook và script huấn luyện RandomForest, tải dữ liệu Berka
├── postman/                        # Bộ Postman Collection 41 APIs & Environment
├── docs/                           # ERD, StarUML Class Diagram, Bản nháp Báo cáo Word & Kịch bản Demo
└── tests/                          # 212 test tự động bằng Pytest (API, Service, Engine thuần Python)
```

---

## 3. Thiết kế Cơ sở Dữ liệu (7 Bảng)

Mọi bảng đạt 2NF vì khóa chính là một cột UUID. `UserAccount`, `Wallet`, `ExpenseCategory`, `MonthlyBudget` đạt 3NF. `ExpenseTransaction`, `RecurringBill`, `BudgetAlertLog` giữ thêm `user_id` (suy ra được qua ví hoặc hạn mức) để lọc theo chủ sở hữu bằng một điều kiện có chỉ mục.

| STT | Tên Bảng (Model) | Vai trò & Các trường cốt lõi | Quan hệ (Relationships) |
| :-: | :--- | :--- | :--- |
| 1 | **`UserAccount`** | Tài khoản người dùng (`id`, `email`, `student_code`, `full_name`, `role`: ADMIN/STUDENT, `monthly_income_limit`, `dorm_area`) | 1-N với `Wallet`, `MonthlyBudget`, `RecurringBill`, `ExpenseTransaction`, `BudgetAlertLog` |
| 2 | **`Wallet`** | Ví/Nguồn tiền của sinh viên (`id`, `user_id`, `name`/`wallet_name`: Tiền mặt/MoMo/Ngân hàng, `balance`/`current_balance`, `currency`, `is_active`) | N-1 với `UserAccount`, 1-N với `ExpenseTransaction` |
| 3 | **`ExpenseCategory`** | Danh mục thu/chi (`id`, `name`: Ăn uống, Tiền KTX, Học phí, Giải trí, `category_type`: INCOME/EXPENSE, `is_essential`: Boolean) | 1-N với `ExpenseTransaction`, `MonthlyBudget`, `RecurringBill` |
| 4 | **`MonthlyBudget`** | Hạn mức ngân sách theo tháng (`id`, `user_id`, `category_id`, `month`, `year`, `allocated_amount`, `spent_amount`, `alert_threshold_pct`) | N-1 với `UserAccount` và `ExpenseCategory` |
| 5 | **`ExpenseTransaction`** | Giao dịch thu/chi chi tiết (`id`, `wallet_id`, `category_id`, `transaction_type`, `amount`, `transaction_date`, `note`, `is_anomaly`, `anomaly_score`) | N-1 với `Wallet` và `ExpenseCategory` |
| 6 | **`RecurringBill`** | Hóa đơn cố định hàng tháng (`id`, `user_id`, `wallet_id`, `category_id`, `title`: Tiền phòng KTX/4G, `amount`, `due_day`, `auto_deduct`, `status`) | N-1 với `UserAccount`, `Wallet` và `ExpenseCategory` |
| 7 | **`BudgetAlertLog`** | Nhật ký cảnh báo & Dự báo (`id`, `user_id`, `budget_id`, `transaction_id`, `alert_type`: WARNING_80/CRITICAL/ANOMALY/BURN_RATE, `message`, `predicted_exhaustion_date`, `is_read`) | N-1 với `UserAccount`, `MonthlyBudget`, `ExpenseTransaction` |

---

## 4. Kiến trúc 3 Bài toán Phân tích & Dự báo (`apps/finance/engines/`)

> Phạm vi v2.1: **không dùng Deep Learning**. Ba bài toán 1–3 đều demo được trên dữ liệu seed, tính tay được và giải thích được bằng 1–2 câu (chi tiết & số liệu kiểm chứng: [docs/analytics_engine_explained.md](docs/analytics_engine_explained.md)). Bài toán 4 là **mô hình ML duy nhất**, train trên dữ liệu ngân hàng thật có nhãn và chỉ là tín hiệu tham khảo ([docs/ml_risk_berka_model_card.md](docs/ml_risk_berka_model_card.md)).

| Bài toán | Thuật toán & Thư viện | Đầu ra (JSON Output) & Kết quả kiểm chứng |
| :--- | :--- | :--- |
| **1. Dự báo Tốc độ Đốt tiền & Ngày Cạn Ví (`BurnRateForecaster`)** | Pandas (`.resample('D').sum()`) gom chi biến đổi theo ngày + Scikit-learn `HuberRegressor` fit trên chuỗi chi theo ngày của chính sinh viên (kháng nhiễu ngày chi đột biến); `< 14` ngày dữ liệu thì dùng trung bình | `daily_burn_rate`, `days_until_exhaustion`, `predicted_exhaustion_date` (ngày ví về 0đ), hạn mức chi an toàn mỗi ngày. Backtest 6 SV: Huber cho MAE thấp nhất, thắng 4/6 SV. |
| **2. Phát hiện Giao dịch Bất thường (`SpendingAnomalyDetector`)** | Robust (Modified) Z-Score `M >= 3,5` **và** rào Tukey `x > Q3 + 1,5·IQR` **và** `x >= 100.000đ`, so sánh theo từng danh mục (Pandas `groupby().transform()`) | Chấm ngay khi tạo giao dịch hoặc quét lại (idempotent); gắn cờ `is_anomaly`, lưu `BudgetAlertLog`, kèm câu lý do tiếng Việt. Đối chiếu 18 nhãn seed: Precision `0,90`, Recall `1,00`. |
| **3. Chấm điểm Sức khỏe Tài chính (`FinancialHealthScorer`)** | Tổng có trọng số 5 thành phần: tiến độ ngân sách 30%, số ngày trụ được 30%, tỷ lệ chi thiết yếu 20%, tỷ lệ bất thường 10%, dòng tiền 10% | `financial_health_score` (0–100), nhãn `SAFE` / `WARNING` / `HIGH_RISK_BROKE`, chi tiết từng thành phần và khuyến nghị `SavingStrategy` (Strategy Pattern). |
| **4. Dự đoán Rủi ro Tài chính bằng ML (`MLRiskClassifier`, tham khảo)** | Scikit-learn `RandomForestClassifier` (400 cây) train offline trên **Berka PKDD'99** (giao dịch ngân hàng thật, 682 khoản vay, 76 vỡ nợ); 9 đặc trưng tỷ lệ từ 60 ngày dòng tiền (dùng chung hàm cho train & serving); nạp 1 lần qua Singleton `MLModelRegistry` | `risk_probability`, `risk_level`, 3 lý do chính, `disclaimer`. Kiểm chứng chéo 5×10: ROC-AUC `0,807` (LogisticRegression `0,741`, luật 1 ngưỡng `0,672`). |

---

## 5. Phân bổ 5 Module - 22 Chức năng - 41 RESTful APIs

> Mỗi API là một cặp phương thức HTTP và đường dẫn. Con số 41 không tính 8 thao tác trên 6 đường dẫn bí danh giữ để tương thích ngược (`auth/refresh/`, `auth/me/`, `budgets/alerts/`, `burn-rate-forecast/`, `cashflow-forecast/`, `detect-anomalies/`); Swagger UI hiển thị cả hai loại, tổng 49 thao tác.

### Module 1: `auth_iam` (Xác thực & Quản trị Người dùng - 8 APIs)
- `POST /api/v1/auth/register/` — Đăng ký tài khoản sinh viên UIT (`@gm.uit.edu.vn` / `@uit.edu.vn`).
- `POST /api/v1/auth/login/` — Đăng nhập nhận cặp JWT (`access`, `refresh`).
- `POST /api/v1/auth/token/refresh/` — Làm mới Access Token.
- `GET, PATCH /api/v1/users/me/` — Xem & cập nhật thông tin hồ sơ cá nhân.
- `PATCH /api/v1/users/me/allowance/` — Cập nhật trợ cấp tháng (`monthly_income_limit`) & khu vực KTX (`dorm_area`).
- `GET /api/v1/admin/users/` & `PATCH /api/v1/admin/users/{user_id}/toggle-status/` — Admin xem danh sách, thống kê hệ thống & khóa/mở tài khoản.

### Module 2: `wallet_mgmt` (Quản lý Ví, Chuyển tiền Nội bộ & Danh mục - 10 APIs)
- `POST /api/v1/wallets/` — Tạo ví mới (`CASH`, `MOMO`, `BANK`).
- `GET /api/v1/wallets/` — Danh sách ví của sinh viên.
- `GET /api/v1/wallets/{wallet_id}/` — Xem chi tiết số dư & biến động ví.
- `PUT /api/v1/wallets/{wallet_id}/` — Cập nhật tên/trạng thái ví.
- `DELETE /api/v1/wallets/{wallet_id}/` — Xóa mềm ví (`Soft Delete`).
- `POST /api/v1/wallets/transfer/` — Chuyển tiền nội bộ giữa 2 ví bọc trong `@transaction.atomic`.
- `GET /api/v1/categories/` — Danh sách danh mục thu/chi.
- `POST /api/v1/categories/` — Thêm danh mục thu/chi mới.
- `PUT, DELETE /api/v1/categories/{category_id}/` — Cập nhật / Xóa mềm danh mục cá nhân.

### Module 3: `transaction` (Giao dịch & Hóa đơn KTX - 9 APIs)
- `POST /api/v1/transactions/` — Ghi nhận giao dịch mới (trừ tiền ví + cộng dồn ngân sách + chấm điểm Anomaly).
- `GET /api/v1/transactions/` — Lọc lịch sử giao dịch nâng cao (theo ngày, danh mục, khoảng tiền, cờ bất thường, từ khóa).
- `PUT /api/v1/transactions/{transaction_id}/` — Sửa giao dịch & đồng bộ lại số dư ví.
- `DELETE /api/v1/transactions/{transaction_id}/` — Xóa mềm giao dịch & hoàn trả số dư ví.
- `GET, POST /api/v1/recurring-bills/` — Danh sách & tạo hóa đơn cố định KTX (Tiền phòng, Điện nước, 4G).
- `PUT, DELETE /api/v1/recurring-bills/{bill_id}/` — Sửa / Xóa mềm hóa đơn định kỳ.
- `POST /api/v1/recurring-bills/{bill_id}/pay/` — Thanh toán tự động hóa đơn định kỳ KTX.

### Module 4: `budget_alert` (Thiết lập Ngân sách & Cảnh báo Tự động - 7 APIs)
- `POST /api/v1/budgets/` — Thiết lập hạn mức ngân sách tháng.
- `GET /api/v1/budgets/` — Xem hạn mức & tiến độ sử dụng ngân sách tháng.
- `PUT, DELETE /api/v1/budgets/{budget_id}/` — Điều chỉnh / Xóa mềm hạn mức ngân sách.
- `POST /api/v1/budgets/clone-previous/` — Sao chép hạn mức tháng trước sang tháng hiện tại.
- `GET /api/v1/alerts/` & `PATCH /api/v1/alerts/{alert_id}/read/` — Danh sách cảnh báo (`WARNING_80`, `CRITICAL`, `ANOMALY`, `BURN_RATE`) & đánh dấu đã đọc.

### Module 5: `analytics_engine` (Phân tích & Dự báo Chi tiêu, Xuất Báo cáo - 7 APIs)
- `GET /api/v1/analytics/burn-rate/` (alias cũ `burn-rate-forecast/`, `cashflow-forecast/`) — Pandas + `HuberRegressor` dự báo tốc độ tiêu tiền và ngày cạn ví.
- `GET /api/v1/analytics/anomalies/` & `POST /api/v1/analytics/anomalies/scan/` (alias cũ `detect-anomalies/`) — Robust Z-Score + IQR theo danh mục, xem và quét đánh dấu các giao dịch đột biến.
- `GET /api/v1/analytics/financial-health/` — Chấm điểm sức khỏe tài chính (thang 100) từ 5 thành phần có trọng số, phân loại `SAFE` / `WARNING` / `HIGH_RISK_BROKE` và gợi ý `SavingStrategy`.
- `GET /api/v1/analytics/spending-structure/` — Thống kê tỷ trọng chi tiêu `Essential` vs `Non-essential` bằng Pandas.
- `GET /api/v1/analytics/export/?export_format=csv|xlsx` — Dùng Strategy Pattern xuất báo cáo tổng hợp ra file `.xlsx` / `.csv`.
- `GET /api/v1/analytics/ml-risk/` — RandomForest (train trên Berka) trả xác suất khó khăn tài chính, mức rủi ro và lý do; **tín hiệu tham khảo** đặt cạnh Health Score.

---

## 6. Hướng dẫn Cài đặt & Khởi động

### Bước 0: Cài thư viện (chỉ làm một lần)
Cần **Python 3.11 trở lên**. Mở PowerShell tại thư mục chứa `manage.py`:
```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```
Trên macOS/Linux dùng `python3 -m venv .venv` và thay `.\.venv\Scripts\python.exe` bằng `.venv/bin/python` trong các lệnh bên dưới.

### Cách 1: Khởi động PostgreSQL 16 bằng Docker & chạy Django trên `.venv`
```powershell
# 1. Tạo file cấu hình rồi khởi động container PostgreSQL 16 (student_expense_db trên cổng 5433)
Copy-Item .env.example .env
docker compose up -d db

# 2. Chạy Migration, Seed bộ dữ liệu Khóa 2024 UIT (1.025 giao dịch / 6 SV 2452xxxx) & Run Server
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_data
.\.venv\Scripts\python.exe manage.py runserver
```

### Cách 2: Chạy ngay không cần Docker (dùng SQLite)
Không kết nối được PostgreSQL thì hệ thống tự chuyển sang SQLite (`db.sqlite3`), không cần file `.env`.
```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_data
.\.venv\Scripts\python.exe manage.py runserver
```

> **Tùy chọn chạy lại / reset dữ liệu demo (`seed_data`) & Dataset CSV**:
> - Lệnh `seed_data` đồng bộ file dataset chuẩn [`data/uit_student_expenses_dataset.csv`](data/uit_student_expenses_dataset.csv) (**1.025 giao dịch** của 6 sinh viên Khóa 2024 `24520001`..`24520006` trong 60 ngày, trong đó SV chính `24520001@gm.uit.edu.vn` có **200 giao dịch**) và hỗ trợ **idempotent** (chạy lặp lại không tạo dữ liệu trùng).
> - Truyền `--reset` nếu muốn làm sạch và sinh lại bộ dữ liệu mẫu: `.\.venv\Scripts\python.exe manage.py seed_data --reset --days 60 --count 200 --seed 221`.
> - Có thể đổi mật khẩu demo qua biến môi trường `SEED_DEMO_ADMIN_PASSWORD` và `SEED_DEMO_STUDENT_PASSWORD` (không commit `.env` chứa secrets thật lên Git). Xem chi tiết tại [`docs/seed_data_guide.md`](docs/seed_data_guide.md).

### Kiểm thử Tự động (Pytest)
```powershell
.\.venv\Scripts\pytest.exe -v
```

### Các Đường dẫn Truy cập khi Server chạy:
- **Swagger UI (41 RESTful APIs)**: http://127.0.0.1:8000/api/schema/swagger/
- **OpenAPI schema (JSON/YAML)**: http://127.0.0.1:8000/api/schema/
- **Thử API có JWT trong Swagger**: gọi `POST /api/v1/auth/login/` bằng email và mật khẩu, sao chép trường `access`, nhấn **Authorize** ở góc trên Swagger, nhập access token rồi gọi `GET /api/v1/wallets/`. Swagger dùng HTTP Bearer; không thêm chữ `Bearer` vào ô token. Token hết hạn có thể làm mới qua `POST /api/v1/auth/token/refresh/`.
- Quy ước request, response và mã lỗi: [docs/api_contract.md](docs/api_contract.md).
- Luồng đăng ký, JWT, hồ sơ và quyền Admin/Student: [docs/auth_iam.md](docs/auth_iam.md).
- [Đọc code và luyện bảo vệ API](docs/huong_dan_bao_ve_api.md) với ba sơ đồ trình tự và kịch bản demo hai phút.
- **Hybrid MVT Web Dashboard**: http://127.0.0.1:8000/dashboard/ *(hỗ trợ `?student=24520001` .. `?student=24520006`)*
- **ReDoc**: http://127.0.0.1:8000/api/schema/redoc/
- **Tài khoản Demo nội bộ sau khi chạy `seed_data`** *(chỉ dùng cho môi trường dev/demo)*:
  - Sinh viên UIT (`STUDENT` - 6 hồ sơ Khóa 2024): `24520001@gm.uit.edu.vn` (đến `24520006@gm.uit.edu.vn`) / Mật khẩu mặc định: `Student@123`
  - Quản trị viên (`ADMIN`): `admin@uit.edu.vn` / Mật khẩu mặc định: `Admin@123`

---

## 7. Phân công Nhiệm vụ 3 Thành viên (Khớp Phụ lục Phân công)

| Thành viên | Nhiệm vụ |
| :--- | :--- |
| **Trương Huy Hoàng (nhóm trưởng)** | Khởi tạo Django/DRF, PostgreSQL và Git workflow. Xây dựng Core, seed data và RBAC dùng chung. Phát triển Analytics Engine, Burn-rate Forecaster, Anomaly Detector, Financial Health Score và mô hình Random Forest. Tích hợp hệ thống và tổng hợp báo cáo. |
| **Phạm Nguyễn Nhật Huy** | Vẽ Class Diagram và sơ đồ kiến trúc. Cấu hình OpenAPI/Swagger, chuẩn hóa API contract. Phát triển các module Auth/IAM (JWT), Budget và Budget Alert. Dùng Pytest kiểm thử Auth, Budget, RBAC và Analytics. Hoàn thiện Postman Collection và Environment cho 41 API. |
| **Lê Huy Hoàng** | Thiết kế ERD, chuẩn hóa CSDL và xây dựng Django Models, migrations. Phát triển các module Wallet, Transaction và Recurring Bill. Đồng bộ số dư ví, ngân sách và xử lý thanh toán. Viết Pytest kiểm thử các module phụ trách. |

