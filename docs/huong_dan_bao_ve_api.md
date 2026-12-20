# Từ đăng nhập đến cảnh báo chi tiêu

**Câu mở đầu khi bảo vệ**

> Em phụ trách xác thực, phân quyền, ngân sách tháng và cảnh báo. Em cũng chuẩn bị Swagger, Pytest và Postman để nhóm kiểm tra API. Em sẽ minh họa bằng một sinh viên đã chi 35.000 đồng rồi mới lập ngân sách. Hệ thống vẫn phải tính đúng khoản chi đó và chỉ cho sinh viên xem dữ liệu của mình.

Đọc ba sơ đồ từ trên xuống. Mũi tên liền là lời gọi, mũi tên đứt là kết quả trả về. Mỗi đường dẫn API bên dưới có tiền tố `/api/v1/`. Trên GitHub, mở tệp ở chế độ Preview để xem sơ đồ.

## 1. Ai đang gửi yêu cầu?

Mở [urls.py](../apps/finance/urls.py) và tìm `auth/login/`. URL này trỏ tới `DocumentedTokenObtainPairView`. Dự án dùng lớp đăng nhập có sẵn của SimpleJWT và bổ sung mô tả cho Swagger. Đó là lý do bạn không tìm thấy hàm kiểm tra mật khẩu đăng nhập trong `auth_views.py`.

```mermaid
sequenceDiagram
    actor SV as Sinh viên
    participant JWT as SimpleJWT
    participant DB as UserAccount
    participant Me as UserProfileAPIView
    SV->>JWT: POST auth/login/ với email và mật khẩu
    JWT->>DB: Xác thực tài khoản
    alt Sai thông tin hoặc bị khóa
        JWT-->>SV: 401
    else Hợp lệ
        JWT-->>SV: 200, access và refresh
        SV->>JWT: GET users/me/ kèm access
        JWT->>Me: Gán người dùng vào request.user
        Me-->>SV: 200, hồ sơ của người gọi
        SV->>JWT: POST auth/token/refresh/ kèm refresh
        JWT-->>SV: 200, access mới
    end
```

**Tự chứng minh bằng Swagger.** Mở [Swagger trên máy](http://127.0.0.1:8000/api/schema/swagger/) khi Django đang chạy. Đăng nhập, sao chép giá trị `access` vào **Authorize**. Swagger tự thêm chữ Bearer. Gọi `GET users/me/`, ghi nhớ `data.id`. Dùng `refresh` lấy access mới, thay token trong Authorize rồi gọi lại. Hai lần phải trả cùng ID. Sau đó dùng tài khoản Student gọi `GET admin/users/` để minh họa lỗi 403. Tránh chiếu mật khẩu hoặc token thật.

| Khi giảng viên hỏi | Mở đúng đoạn code và giải thích |
|---|---|
| Đăng ký khác đăng nhập ở đâu? | [StudentRegistrationSerializer](../apps/finance/serializers/auth_serializers.py) kiểm tra MSSV, chuẩn hóa email, kiểm tra trùng và mật khẩu. [create_user](../apps/finance/models/user.py) dùng `set_password` để lưu giá trị băm. Đăng nhập dùng tài khoản đã tồn tại để cấp token. |
| Vì sao không sửa được vai trò? | [UserProfileAPIView.patch](../apps/finance/views/auth_views.py) truyền `request.user` vào serializer. Các trường `role`, `student_code`, `email` chỉ đọc. PATCH có thể trả 200 cho phần hợp lệ, nên cần xem dữ liệu sau khi cập nhật. |
| Xác thực khác phân quyền thế nào? | Xác thực xác định người gửi. [IsAdmin](../core/permissions.py) kiểm tra quyền người gửi. `AdminUserToggleStatusAPIView` còn kiểm tra tài khoản đích phải là Student. Thiếu hoặc sai token trả 401. Đã đăng nhập nhưng thiếu quyền trả 403. |

## 2. Vì sao lập ngân sách sau khi chi vẫn đúng?

Ví dụ trong [Postman](postman/README.md), sinh viên vừa chi 35.000 đồng vào một danh mục mới. Sau đó sinh viên đặt hạn mức 2.000.000 đồng cho danh mục ấy trong cùng tháng.

```mermaid
sequenceDiagram
    actor SV as Sinh viên
    participant V as BudgetListCreateAPIView
    participant S as MonthlyBudgetSerializer
    participant B as BudgetService
    participant R as BudgetRepository
    participant T as TransactionRepository
    SV->>V: POST budgets/
    V->>S: Kiểm tra danh mục, tháng, năm và số tiền
    S-->>V: validated_data
    V->>B: create_budget với ID từ request.user
    B->>R: find_period_budget
    alt Đã có ngân sách cùng kỳ và danh mục
        B-->>V: BusinessLogicException
        V-->>SV: 400
    else Chưa có
        B->>T: get_monthly_expense_sum
        T-->>B: 35.000 đồng
        B->>R: Lưu hạn mức và tổng đã chi
        B->>B: Gọi dịch vụ kiểm tra ngưỡng
        B-->>V: MonthlyBudget
        V-->>SV: 201, đã dùng 1,75%
    end
```

**Đọc code trong VS Code.** Nhấn Ctrl+P để mở tệp rồi Ctrl+Shift+O để tìm tên hàm trong tệp.

| Thứ tự | Tệp và hàm | Điều cần chỉ ra |
|---|---|---|
| 1 | [budget_views.py](../apps/finance/views/budget_views.py) · `BudgetListCreateAPIView.post` | View nhận JSON, yêu cầu kiểm tra dữ liệu và lấy chủ ngân sách từ JWT. |
| 2 | [budget_serializers.py](../apps/finance/serializers/budget_serializers.py) · `validate_category` | Chấp nhận danh mục chi chung hoặc của chính mình. `null` là ngân sách tổng. `spent_amount` chỉ đọc. |
| 3 | [budget_service.py](../apps/finance/services/budget_service.py) · `create_budget` | Kiểm tra trùng rồi tính khoản đã chi trước khi lưu. |
| 4 | [transaction_repo.py](../apps/finance/repositories/transaction_repo.py) · `get_monthly_expense_sum` | Cộng các khoản chi còn hiệu lực theo chủ sở hữu, tháng, năm và danh mục nếu có. |
| 5 | [budget.py](../apps/finance/models/budget.py) · `MonthlyBudget` | Model định nghĩa dữ liệu và ràng buộc duy nhất. Còn lại 1.965.000 đồng. |

**Sao chép sang tháng sau.** Trong `clone_previous_month_budgets`, hàm `_previous_budgets` tìm kỳ nguồn. Tháng 1/2027 lấy từ tháng 12/2026. Nếu tháng đích đã có ngân sách, API trả 400 để tránh ghi đè. Mỗi ngân sách mới giữ danh mục, hạn mức và ngưỡng. Nếu tháng 1 đã chi 25.000 đồng, kết quả phải là 25.000 đồng dù tháng 12 đã chi 35.000 đồng.

## 3. Tại sao không có cảnh báo lặp?

Dùng ví dụ riêng với hạn mức 100.000 đồng cho dễ tính. Mỗi lần thêm khoản chi, [TransactionService.record_transaction](../apps/finance/services/transaction_service.py) kiểm tra số dư, cập nhật ví, lưu giao dịch rồi gọi dịch vụ ngân sách.

```mermaid
sequenceDiagram
    participant T as TransactionService
    participant B as BudgetService
    participant R as TransactionRepository
    participant A as BudgetAlertService
    participant L as BudgetRepository
    T->>B: sync_budgets_on_expense
    B->>L: Tìm ngân sách tổng và danh mục phù hợp
    loop Mỗi ngân sách
        B->>B: Ghi nhớ số đã chi trước đó
        B->>R: Tính lại tổng chi
        R-->>B: Số chi mới
        B->>B: Lưu spent_amount
        B->>A: evaluate_transition
        opt Vừa chạm ngưỡng cảnh báo dưới 100%
            A->>L: Ghi WARNING_80
        end
        opt Vừa chạm hoặc vượt hạn mức
            A->>L: Ghi CRITICAL
        end
    end
```

| Chi thêm | Tổng đã chi | Tỷ lệ | Cảnh báo ngân sách mới |
|---:|---:|---:|---|
| 79.000 | 79.000 | 79% | Chưa có |
| 1.000 | 80.000 | 80% | WARNING_80 |
| 19.000 | 99.000 | 99% | Không ghi lặp |
| 1.000 | 100.000 | 100% | CRITICAL |
| 1.000 | 101.000 | 101% | Không ghi lặp |

**Câu hỏi dễ gặp:** Nếu chi một lần từ 79% lên 101% thì sao?

Mở [evaluate_transition](../apps/finance/services/budget_alert_service.py). Hai câu `if` độc lập nên cả hai mốc đều được ghi. Nếu người dùng đặt ngưỡng cảnh báo bằng 100%, chỉ ghi CRITICAL. Khi hạ ngưỡng từ 90% xuống 80% ở mức chi 85%, hệ thống cũng ghi cảnh báo vì trước đó người dùng còn dưới ngưỡng cũ.

**Khi sửa hoặc xóa giao dịch**, `recalculate_period_budgets` tính lại các ngân sách của kỳ bị ảnh hưởng. Hàm này và luồng thêm giao dịch cùng dùng `_sync_budget`. Việc đọc danh sách dùng `_calculate_spent` để tính lại số hiển thị mà không phát cảnh báo.

## 4. Tra nhanh các API khi trình bày

Các đường dẫn dùng chung tiền tố `/api/v1/`. Thay `{id}` bằng UUID bản ghi. Các đường dẫn phụ dùng cùng lớp xử lý với đường dẫn chính.

| Đường dẫn | Thao tác và kết quả cần quan sát |
|---|---|
| `auth/register/`, `auth/login/`, `auth/token/refresh/` | POST lần lượt tạo sinh viên, nhận cặp token, đổi refresh lấy access. `auth/refresh/` cũng làm mới token. |
| `users/me/`, `auth/me/` | GET xem hồ sơ, PATCH cập nhật trường cho phép. PATCH `users/me/allowance/` cập nhật trợ cấp và nơi ở. |
| `admin/users/`, `admin/users/{id}/toggle-status/` | GET danh sách và thống kê. PATCH đảo trạng thái sinh viên, gọi hai lần sẽ đổi lại. |
| `wallets/`, `wallets/{id}/`, `wallets/transfer/` | GET danh sách, POST tạo ví. Theo ID có GET, PUT, DELETE. POST chuyển tiền cần hai ví, kiểm tra số dư cả hai. |
| `categories/`, `categories/{id}/` | GET danh sách, POST tạo danh mục, PUT sửa hoặc DELETE xóa theo ID. Chọn danh mục chi cho ví dụ ngân sách. |
| `transactions/`, `transactions/{id}/` | POST ghi giao dịch, GET lọc danh sách, PUT sửa, DELETE xóa. Kiểm tra lại ví và ngân sách sau thao tác. |
| `recurring-bills/`, `recurring-bills/{id}/`, `recurring-bills/{id}/pay/` | GET danh sách, POST tạo, PUT sửa, DELETE xóa. POST thanh toán lần hai trong cùng kỳ phải bị từ chối. |
| `budgets/`, `budgets/{id}/` | POST lập ngân sách, GET lọc theo tháng, năm và danh mục. PUT sửa hạn mức hoặc ngưỡng. DELETE xóa mềm. |
| `budgets/clone-previous/` | POST gửi tháng và năm **đích**. Kiểm tra cấu hình được sao chép và số tiền đã chi được tính lại. |
| `alerts/`, `budgets/alerts/`, `alerts/{id}/read/` | GET lịch sử của người gọi. PATCH đánh dấu đã đọc. Gọi lại vẫn giữ `is_read=true`. |
| `analytics/burn-rate-forecast/`, `analytics/cashflow-forecast/`, `analytics/burn-rate/` | GET dự báo tốc độ chi và thời gian còn có thể chi tiêu. |
| `analytics/detect-anomalies/`, `analytics/anomalies/` | GET hoặc POST để kiểm tra các khoản chi bất thường. Một khoản bất thường có thể xuất hiện ngay cả khi ngân sách chưa đạt 80%. |
| `analytics/financial-health/`, `analytics/spending-structure/`, `analytics/export/` | GET lần lượt xem điểm sức khỏe tài chính, xem cơ cấu chi và tải báo cáo. |

## 5. Kịch bản luyện nói trong 2 phút

| Thời gian | Thao tác | Câu nói gợi ý |
|---|---|---|
| 0–25 giây | Mở Swagger và hồ sơ đã đăng nhập | “Máy chủ xác định em từ access token. Em thử gọi API quản trị bằng tài khoản sinh viên và nhận 403.” |
| 25–65 giây | Mở kết quả bước 22 trong [Postman](postman/README.md) với `demo_mode=true` | “Em ghi chi 35.000 đồng trước, lập ngân sách sau. Tổng chi do máy chủ cộng từ giao dịch. Trong danh mục mới này, em đã dùng 1,75%.” |
| 65–95 giây | Mở [test_budget_alerts.py](../tests/test_budget_alerts.py), tìm `test_threshold_boundaries_and_no_continuous_duplicates` | “Để thử ngưỡng, em dùng bộ dữ liệu riêng. 80% sinh một cảnh báo, 99% không lặp, 100% sinh thêm cảnh báo hết hạn mức.” |
| 95–120 giây | Mở [test_monthly_budgets.py](../tests/test_monthly_budgets.py), tìm `test_owner_category_and_budget_are_isolated` | “Em kiểm tra cả trường hợp sinh viên dùng danh mục của người khác. API từ chối ngay cả khi người gọi biết ID.” |

**Tự kiểm tra trước khi lên trình bày**

- **Tại sao tách Service và Repository?** Service quyết định có được sao chép hay không. Repository trả lời tháng đích đã có ngân sách chưa. Đổi cách truy vấn vẫn có thể giữ nguyên quy tắc.
- **Nếu lưu giao dịch gặp lỗi sau khi đã trừ tiền?** `@transaction.atomic` gom các thay đổi vào một giao dịch cơ sở dữ liệu. Khi ngoại lệ thoát khỏi khối, các thay đổi trong khối được hoàn tác. Việc khóa hàng bằng `select_for_update` phụ thuộc hệ quản trị, SQLite không kiểm chứng được khóa hàng như PostgreSQL.
- **Tại sao cần cả Postman và Pytest?** Postman cho thấy các API trao đổi token và ID thế nào. Pytest tạo dữ liệu riêng để thử chính xác từng trường hợp, kể cả lúc đổi năm và truy cập trái quyền.
- **Vì sao bước 22 không lấy ngay dòng đầu tiên?** Nếu bộ lọc sai, dòng đầu có thể là ngân sách tổng. Runner đối chiếu ID và danh mục với bước 23 trước khi cho phép sửa hoặc xóa.

Chạy ba bài minh họa trong PowerShell tại thư mục có `manage.py`. Pytest dùng cơ sở dữ liệu kiểm thử riêng.

```powershell
$env:USE_SQLITE = 'True'
.\.venv\Scripts\python.exe -m pytest -v -k "registered_student_can_refresh or threshold_boundaries or owner_category_and_budget"
```

Xem thêm [kiểm thử đăng nhập](../tests/test_auth.py), [hướng dẫn Auth](auth_iam.md) và [kiểm thử Analytics](../tests/test_analytics_api.py).
