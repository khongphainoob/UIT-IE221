# Bộ Kiểm Thử Tự Động Postman (10 Folder Theo Chức Năng)

Thư mục `postman/` chứa bộ API Test Automation cho toàn bộ hệ thống **Student Expense Analytics API (IE221 - UIT)**, hỗ trợ đồng bộ 2 chuẩn:

1. **Chuẩn Postman v3 Git-Native (YAML — Khuyến nghị khi dùng Git/CLI)**:
   - Collection 10 folder: [`collections/ie221-student-expense-api/`](collections/ie221-student-expense-api/)
   - Environment local: [`environments/IE221_Local.environment.yaml`](environments/IE221_Local.environment.yaml)
2. **Chuẩn Postman v2.1 (JSON — Import 1 click vào Postman Desktop)**:
   - Collection JSON: [`IE221_Collection.json`](IE221_Collection.json)
   - Environment JSON: [`IE221_Environment.json`](IE221_Environment.json)

3. **Bộ demo khi báo cáo**: [`IE221_Demo_Collection.json`](IE221_Demo_Collection.json), 29 request theo đúng thứ tự kịch bản, từ đăng ký tài khoản mới đến khóa tài khoản. Import một file là chạy được, không cần Environment.

---

## 1. Cấu trúc 10 Folder theo Chức năng (56 Requests + Assertions tự động, phủ đủ 41 APIs)

| # | Folder chức năng | Số request | Phạm vi kiểm thử tự động (`pm.test`) |
| :-: | :--- | :-: | :--- |
| 1 | `01-Auth-And-Users` | 12 | Đăng ký email UIT, Login JWT, Refresh token, xem/sửa Profile, Allowance, Admin khóa tài khoản vừa đăng ký, kiểm tra RBAC (`403` khi Student gọi API Admin, `200` với Admin) |
| 2 | `02-Wallets-And-Transfer` | 7 | CRUD Ví tiền, chuyển tiền nội bộ `@transaction.atomic`, kiểm tra chuyển vượt số dư trả `400 insufficient_balance`, xóa ví tạm |
| 3 | `03-Categories-And-Transactions` | 8 | Thêm/sửa/xóa danh mục thu/chi, ghi nhận chi tiêu thường (`is_anomaly=false`), lọc theo khoảng tiền, sửa giao dịch đồng bộ ví, xóa hoàn tiền |
| 4 | `04-Recurring-Bills-KTX` | 6 | Xem/tạo/sửa/xóa hóa đơn định kỳ KTX, kích hoạt thanh toán tự động chuyển `PAID` + sinh giao dịch trừ ví, dọn dẹp dữ liệu tạm |
| 5 | `05-Budgets-And-Alerts` | 7 | Thiết lập ngân sách tháng, điều chỉnh hạn mức, `clone-previous/` từ tháng trước (400 nếu tháng đích đã có ngân sách), xem danh sách cảnh báo, đánh dấu cảnh báo đã đọc |
| 6 | `06-Analytics-Burn-Rate` | 2 | `GET /api/v1/analytics/burn-rate/` (`huber_daily_trend`, đối chiếu 4 phương pháp), test biên `lookback_days=0 -> 400` |
| 7 | `07-Analytics-Anomalies-And-Scan` | 3 | `GET /api/v1/analytics/anomalies/` (`robust_z+iqr`, có `reason` tiếng Việt) + gọi `POST /scan/` **2 lần** chứng minh `newly_flagged=[]` (idempotent) |
| 8 | `08-Analytics-Health-And-Structure` | 3 | `GET /api/v1/analytics/financial-health/` (5 thành phần + `SavingStrategy`), `GET /api/v1/analytics/spending-structure/` (`pandas_groupby_pivot`), `GET /api/v1/analytics/ml-risk/` (RandomForest train trên Berka) |
| 9 | `09-Analytics-Export-CSV-Excel` | 3 | Xuất CSV (`text/csv`, RFC 5987 `filename*`), xuất Excel (`.xlsx`), kiểm tra `export_format=pdf -> 400` |
| 10 | `10-Security-And-Edge-Cases` | 5 | Thiếu token `-> 401`, chống IDOR (`?user_id=<SV khác>` không lộ dữ liệu), `start_date > end_date -> 400`, khoảng `> 366 ngày -> 400`, route `deprecated` |

---

## 2. Cách chạy bằng Postman CLI

### A. Chạy server Django + seed dữ liệu mẫu (`seed=221`)
```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_data --reset --seed 221
.\.venv\Scripts\python.exe manage.py runserver
```

### B. Chạy toàn bộ 10 folder (56 requests)
```powershell
postman collection run postman/collections/ie221-student-expense-api -e postman/environments/IE221_Local.environment.yaml
```

### C. Chạy riêng **1 folder chức năng cụ thể** bằng cờ `-i`
Mỗi folder đều có script tự đăng nhập JWT khi chạy độc lập:
```powershell
# Chỉ test Burn-Rate Forecaster
postman collection run postman/collections/ie221-student-expense-api -e postman/environments/IE221_Local.environment.yaml -i "06-Analytics-Burn-Rate"

# Chỉ test Anomaly & Idempotent Scan
postman collection run postman/collections/ie221-student-expense-api -e postman/environments/IE221_Local.environment.yaml -i "07-Analytics-Anomalies-And-Scan"

# Chỉ test Bảo mật Auth/IDOR & Edge Cases
postman collection run postman/collections/ie221-student-expense-api -e postman/environments/IE221_Local.environment.yaml -i "10-Security-And-Edge-Cases"
```

### D. Lint kiểm tra hợp lệ trước khi commit
```powershell
postman collection lint postman/collections/ie221-student-expense-api -f warning
postman environment lint postman/environments/IE221_Local.environment.yaml --fail-severity warning
```

---

## 3. Cách mở bằng Postman Desktop (GUI)
1. Mở Postman Desktop → **Import** 2 file JSON:
   - `postman/IE221_Collection.json`
   - `postman/IE221_Environment.json`
2. Ở góc trên bên phải, chọn Environment **`IE221_Student_Expense_API_Local`**.
3. Chọn bất kỳ folder nào trong 10 folder (`06-Analytics-Burn-Rate`, `07-Analytics-Anomalies-And-Scan`...) → bấm **Run** để chạy toàn folder hoặc bấm **Send** từng request.
