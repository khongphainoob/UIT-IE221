"""Content of the design appendix (Hình 12-24, Bảng 4-8). Called by build_report.py with its helpers."""

FUNCS = [
    ("*Phân hệ 1. Xác thực và quản trị (4 chức năng, 8 API)",),
    ("FR-01", "Đăng ký tài khoản", "Chỉ nhận email @gm.uit.edu.vn hoặc @uit.edu.vn, MSSV đúng 8 chữ số, không trùng tài khoản đã có. Mật khẩu "
     "được băm trước khi lưu; vai trò luôn là STUDENT, người gửi không tự chọn được.", "POST /auth/register/"),
    ("FR-02", "Đăng nhập, làm mới token", "Đúng email và mật khẩu thì trả access token (2 giờ) và refresh token (7 ngày). Tài khoản bị khóa "
     "không đăng nhập được và token cũ cũng hết tác dụng.", "POST /auth/login/\nPOST /auth/token/refresh/"),
    ("FR-03", "Hồ sơ, trợ cấp tháng", "Xem hồ sơ; sửa họ tên, khu ký túc xá và trợ cấp tháng. Email, MSSV và vai trò chỉ đọc.",
     "GET, PATCH /users/me/\nPATCH /users/me/allowance/"),
    ("FR-04", "Quản trị tài khoản", "Quản trị viên xem số người dùng, ví, giao dịch, tổng số dư và khóa hoặc mở tài khoản sinh viên; không khóa "
     "được quản trị viên khác.", "GET /admin/users/\nPATCH /admin/users/{id}/toggle-status/"),
    ("*Phân hệ 2. Ví tiền và danh mục (4 chức năng, 10 API)",),
    ("FR-05", "Tạo, xem, cập nhật ví", "Mỗi sinh viên có nhiều ví (tiền mặt, MoMo, ngân hàng, khác); số dư không được âm.",
     "GET, POST /wallets/\nGET, PUT /wallets/{id}/"),
    ("FR-06", "Xóa mềm ví", "Đặt is_deleted = True, giao dịch cũ của ví vẫn còn để tra cứu.", "DELETE /wallets/{id}/"),
    ("FR-07", "Chuyển tiền giữa hai ví", "Khóa hai ví, kiểm tra số dư ví nguồn, trừ và cộng trong cùng một giao dịch cơ sở dữ liệu (Hình 19).",
     "POST /wallets/transfer/"),
    ("FR-08", "Danh mục thu chi", "Sinh viên thấy danh mục dùng chung và danh mục riêng; chỉ sửa, xóa được danh mục riêng. Cờ is_essential tách chi "
     "thiết yếu.", "GET, POST /categories/\nPUT, DELETE /categories/{id}/"),
    ("*Phân hệ 3. Giao dịch và hóa đơn định kỳ (5 chức năng, 9 API)",),
    ("FR-09", "Ghi nhận thu, chi", "Khóa ví, kiểm tra số dư, chấm bất thường, lưu giao dịch, cập nhật hạn mức và sinh cảnh báo (Hình 6).",
     "POST /transactions/"),
    ("FR-10", "Sửa khoản thu, chi", "Bù phần chênh lệch vào số dư ví; tính lại hạn mức của cả tháng cũ và tháng mới nếu đổi ngày. Giao dịch chuyển ví không cho sửa số tiền.",
     "PUT /transactions/{id}/"),
    ("FR-11", "Xóa mềm khoản thu, chi", "Hoàn tiền về ví nếu là khoản chi, thu lại nếu là khoản thu, rồi tính lại hạn mức. Giao dịch chuyển ví không cho xóa, phải chuyển ngược lại.",
     "DELETE /transactions/{id}/"),
    ("FR-12", "Tra cứu, lọc giao dịch", "Lọc theo ví, danh mục, loại, khoảng ngày, khoảng tiền, cờ bất thường và từ khóa trong ghi chú.",
     "GET /transactions/"),
    ("FR-13", "Hóa đơn định kỳ", "Lưu tiền phòng, điện nước, gói mạng theo tháng, quý hoặc học kỳ; mỗi kỳ chỉ thanh toán một lần (Hình 20).",
     "GET, POST /recurring-bills/\nPUT, DELETE /recurring-bills/{id}/\nPOST /recurring-bills/{id}/pay/"),
    ("*Phân hệ 4. Ngân sách và cảnh báo (4 chức năng, 7 API)",),
    ("FR-14", "Lập, điều chỉnh hạn mức", "Đặt hạn mức cho cả tháng hoặc từng danh mục chi, ngưỡng cảnh báo từ 10% đến 100%. Khoản đã chi trước khi "
     "lập hạn mức vẫn được tính.", "POST /budgets/\nPUT, DELETE /budgets/{id}/"),
    ("FR-15", "Sao chép hạn mức tháng trước", "Chỉ chép hạn mức và ngưỡng, còn số đã chi tính theo tháng mới; tháng đích đã có hạn mức thì báo lỗi.",
     "POST /budgets/clone-previous/"),
    ("FR-16", "Theo dõi tiến độ", "Trả số đã chi, số còn lại và phần trăm sử dụng, tính lại từ bảng giao dịch mỗi lần xem.", "GET /budgets/"),
    ("FR-17", "Hộp thư cảnh báo", "Liệt kê cảnh báo ngưỡng, vượt hạn mức và chi bất thường của chính sinh viên; đánh dấu đã đọc.",
     "GET /alerts/\nPATCH /alerts/{id}/read/"),
    ("*Phân hệ 5. Phân tích và dự báo (5 chức năng, 7 API)",),
    ("FR-18", "Dự báo ngày cạn ví", "Ước lượng tốc độ chi mỗi ngày, số ngày còn trụ và hạn mức gợi ý mỗi ngày (Hình 23).", "GET /analytics/burn-rate/"),
    ("FR-19", "Phát hiện chi bất thường", "GET chỉ xem báo cáo; POST quét, gắn cờ và tạo cảnh báo, chạy lại không sinh cảnh báo trùng (Hình 24).",
     "GET /analytics/anomalies/\nPOST /analytics/anomalies/scan/"),
    ("FR-20", "Sức khỏe tài chính, rủi ro", "Chấm điểm 0–100 từ 5 thành phần kèm lời khuyên (Hình 22, Bảng 6); mô hình RandomForest trả xác suất rủi ro để "
     "tham khảo.", "GET /analytics/financial-health/\nGET /analytics/ml-risk/"),
    ("FR-21", "Cơ cấu chi tiêu, dashboard", "Tỷ trọng chi thiết yếu và không thiết yếu theo danh mục, theo tuần; trang /dashboard/ tổng hợp các chỉ số.",
     "GET /analytics/spending-structure/"),
    ("FR-22", "Xuất báo cáo", "Xuất tệp CSV hoặc Excel trong khoảng ngày chọn, có chống chèn công thức.", "GET /analytics/export/"),
]

COLS = [
    ("*Cột chung của mọi bảng (kế thừa BaseModel)",),
    ("id", "uuid", "PK", "Khóa chính, sinh tự động bằng UUIDv4"),
    ("created_at, updated_at", "timestamptz", "NOT NULL", "Thời điểm tạo và thời điểm cập nhật gần nhất"),
    ("is_deleted", "boolean", "mặc định false", "Cờ xóa mềm; truy vấn mặc định bỏ qua bản ghi đã xóa"),
    ("*finance_user_account: tài khoản (thêm các cột xác thực có sẵn của Django)",),
    ("email", "varchar(254)", "UNIQUE", "Email trường, dùng để đăng nhập"),
    ("student_code", "varchar(20)", "UNIQUE, NULL", "MSSV; quản trị viên có thể để trống"),
    ("full_name", "varchar(150)", "NOT NULL", "Họ tên"),
    ("role", "varchar(20)", "ADMIN, STUDENT", "Vai trò, dùng để phân quyền"),
    ("monthly_income_limit", "numeric(15,2)", "CHECK ≥ 0", "Trợ cấp tháng, mặc định 4.500.000 đ"),
    ("dorm_area", "varchar(120)", "", "Khu ký túc xá hoặc nơi trọ"),
    ("is_active", "boolean", "mặc định true", "false là tài khoản bị khóa"),
    ("*finance_wallet: ví tiền",),
    ("user_id", "uuid", "FK, CASCADE", "Chủ ví"),
    ("name", "varchar(100)", "NOT NULL", "Tên ví do sinh viên đặt"),
    ("wallet_type", "varchar(20)", "CASH, MOMO, BANK, OTHER", "Loại ví"),
    ("balance", "numeric(15,2)", "CHECK ≥ 0", "Số dư hiện tại"),
    ("currency, is_active", "varchar(10), boolean", "mặc định VND, true", "Đơn vị tiền và trạng thái sử dụng"),
    ("*finance_expense_category: danh mục thu chi",),
    ("user_id", "uuid", "FK, NULL", "NULL là danh mục dùng chung"),
    ("name, description", "varchar(100), text", "", "Tên và mô tả"),
    ("category_type", "varchar(20)", "EXPENSE, INCOME", "Danh mục chi hay thu"),
    ("is_essential", "boolean", "mặc định true", "Chi thiết yếu, dùng khi tính điểm sức khỏe tài chính"),
    ("*finance_expense_transaction: giao dịch",),
    ("user_id, wallet_id", "uuid", "FK, CASCADE", "Chủ giao dịch và ví thực hiện"),
    ("category_id", "uuid", "FK, SET NULL", "Danh mục, có thể trống"),
    ("transaction_type", "varchar(20)", "EXPENSE, INCOME, TRANSFER", "Khoản chi, khoản thu hoặc chuyển ví"),
    ("amount", "numeric(15,2)", "CHECK > 0", "Số tiền"),
    ("transaction_date", "timestamptz", "có chỉ mục", "Thời điểm phát sinh"),
    ("note", "varchar(255)", "", "Ghi chú"),
    ("is_anomaly, anomaly_score", "boolean, float", "do hệ thống ghi", "Cờ và điểm bất thường"),
    ("*finance_monthly_budget: hạn mức tháng",),
    ("user_id", "uuid", "FK, CASCADE", "Chủ hạn mức"),
    ("category_id", "uuid", "FK, SET NULL", "NULL là hạn mức tổng của cả tháng"),
    ("month, year", "smallint", "CHECK 1–12, 2020–2100", "Kỳ áp dụng; UNIQUE cùng sinh viên và danh mục"),
    ("allocated_amount", "numeric(15,2)", "CHECK > 0", "Hạn mức"),
    ("spent_amount", "numeric(15,2)", "CHECK ≥ 0", "Đã chi, tính lại từ bảng giao dịch"),
    ("alert_threshold_pct", "smallint", "CHECK 10–100", "Ngưỡng cảnh báo, mặc định 80"),
    ("*finance_recurring_bill: hóa đơn định kỳ",),
    ("user_id", "uuid", "FK, CASCADE", "Chủ hóa đơn"),
    ("wallet_id, category_id", "uuid", "FK, SET NULL", "Ví trả mặc định và danh mục"),
    ("title, amount", "varchar(120), numeric(15,2)", "amount CHECK > 0", "Tên và số tiền hóa đơn"),
    ("due_day", "smallint", "CHECK 1–31", "Ngày đến hạn trong tháng"),
    ("frequency", "varchar(20)", "MONTHLY, QUARTERLY, SEMESTER", "Chu kỳ thanh toán"),
    ("status, last_paid_at", "varchar(20), timestamptz", "PENDING, PAID, OVERDUE", "Trạng thái và lần trả gần nhất"),
    ("auto_deduct, is_active", "boolean", "", "Đánh dấu tự động trừ và còn sử dụng"),
    ("*finance_budget_alert_log: nhật ký cảnh báo",),
    ("user_id", "uuid", "FK, CASCADE", "Người nhận"),
    ("budget_id, transaction_id", "uuid", "FK, SET NULL", "Hạn mức và giao dịch gây ra cảnh báo"),
    ("alert_type", "varchar(25)", "6 loại", "WARNING_80, CRITICAL, ANOMALY…"),
    ("message", "text", "NOT NULL", "Nội dung gửi sinh viên"),
    ("predicted_exhaustion_date", "date", "NULL", "Dành cho cảnh báo ngày cạn ví"),
    ("is_read", "boolean", "mặc định false", "Đã đọc hay chưa"),
]

TESTS = [
    ("Đăng ký bằng email ngoài trường", "email sinhvien@gmail.com", "HTTP 400, không tạo tài khoản", "~test_auth"),
    ("Khóa tài khoản đang đăng nhập", "Đặt is_active = False rồi dùng token cũ, đăng nhập lại, làm mới token", "Cả ba yêu cầu đều nhận HTTP 401",
     "~test_auth"),
    ("Chuyển tiền thành công", "Ví A 1.000.000 đ, ví B 500.000 đ, chuyển 250.000 đ", "A còn 750.000 đ, B có 750.000 đ", "~test_wallet_transfer"),
    ("Chuyển quá số dư", "Cùng hai ví, chuyển 5.000.000 đ", "HTTP 400 insufficient_balance; số dư hai ví giữ nguyên", "~test_wallet_transfer"),
    ("Ghi khoản chi chạm ngưỡng", "Hạn mức 500.000 đ, đã chi 380.000 đ, chi thêm 50.000 đ", "Ví giảm 50.000 đ; đã chi 430.000 đ (86%); có cảnh báo "
     "WARNING_80", "~test_transactions"),
    ("Đổi ngày khoản chi sang tháng khác", "Khoản 70.000 đ từ 23:59 ngày 31/01 thành 00:00 ngày 01/02, giờ Việt Nam", "Hạn mức tháng 1 về 0, tháng 2 "
     "thành 70.000 đ", "~test_transactions"),
    ("Trả hóa đơn hai lần trong một kỳ", "Trả 50.000 đ bằng ví A rồi trả lại bằng ví B", "Lần hai nhận HTTP 400; chỉ có 1 giao dịch, ví B không đổi",
     "~test_transactions"),
    ("Không cảnh báo trùng", "Hạn mức 100 đ, chi lần lượt 79, 1, 19, 1, 1 đ", "Cảnh báo chỉ xuất hiện ở mốc 80 đ và 100 đ, tổng cộng 2",
     "~test_budget_alerts"),
    ("Một khoản vượt cả hai ngưỡng", "Hạn mức 100 đ, chi một lần 120 đ", "Sinh đủ WARNING_80 và CRITICAL", "~test_budget_alerts"),
    ("Ngày chi đột biến không làm lệch dự báo", "30 ngày chi 50.000 đ, ngày 16 chi thêm 1.500.000 đ", "Huber 50.000 đ/ngày; trung bình 100.000; "
     "tuyến tính 104.839", "~engines/test_burn_rate"),
    ("Nhiều khoản bất thường cùng lúc", "14 khoản 35.000–48.000 đ và 3 khoản từ 900.000 đ", "Gắn cờ đúng 3 khoản, trong khi Z-Score thường đều dưới 2,5",
     "~engines/ test_anomaly_detector"),
    ("Thiếu tệp mô hình", "Gọi /analytics/ml-risk/ khi không có tệp .joblib", "HTTP 503 model_unavailable", "~test_ml_risk_api"),
]


def write(P, H, SUB, FIG, TABLE, D):
    H("PHỤ LỤC THIẾT KẾ CHI TIẾT")
    P("Phụ lục này bổ sung cho mục 2, 3 và 4: mô tả từng chức năng, từng cột dữ liệu, sơ đồ lớp của mỗi phân hệ và các luồng xử lý chính. "
      "Tên lớp, phương thức, tham số và mã lỗi được lấy từ mã nguồn nộp kèm.")

    SUB("A. Use case và danh mục chức năng")
    P("Sơ đồ use case cho biết mỗi loại người dùng làm được gì và chức năng nào kéo theo chức năng nào [Hình 12].")
    FIG(D / "hinh12_use_case.png", "Hình 12. Sơ đồ use case của hệ thống", max_h=14.2)
    P("Sinh viên dùng 13 nhóm thao tác bên trái; quản trị viên đăng nhập chung một cổng nhưng có thêm hai thao tác riêng. Ba use case màu cam "
      "không cần người dùng bấm mà tự chạy khi có khoản chi: ghi nhận khoản chi luôn bao gồm («include») việc chấm bất thường "
      "và cập nhật ngân sách, còn cảnh báo chỉ sinh ra («extend») khi khoản chi bất thường hoặc hạn mức vừa vượt ngưỡng. Thanh toán hóa đơn dùng lại "
      "toàn bộ luồng ghi nhận khoản chi, nên cũng được kiểm tra số dư và cảnh báo như một khoản chi thường.")
    P("Bảng sau mô tả cách xử lý của từng chức năng và 41 thao tác API tương ứng [Bảng 4]. Mọi đường dẫn đều có tiền tố /api/v1.")
    TABLE(["Mã", "Chức năng", "Cách xử lý", "API"], FUNCS, widths=[1.5, 3.2, 6.3, 5.0], caption="Bảng 4. Mô tả 22 chức năng và API tương ứng", split=True)

    SUB("B. Từ điển dữ liệu")
    P("Hình 1 chỉ cho thấy tên cột và quan hệ. Kiểu dữ liệu, ràng buộc và ý nghĩa của từng cột được liệt kê ở bảng sau [Bảng 5].")
    TABLE(["Cột", "Kiểu", "Ràng buộc, giá trị", "Ý nghĩa"], COLS, widths=[4.4, 3.2, 3.6, 4.8], caption="Bảng 5. Từ điển dữ liệu của 7 bảng", split=True)
    P("Khóa ngoại dùng hai cách xử lý khi bản ghi gốc bị xóa hẳn. CASCADE áp dụng cho quan hệ sở hữu, ví dụ xóa tài khoản thì xóa luôn ví. SET NULL áp "
      "dụng cho quan hệ tham chiếu, ví dụ xóa danh mục thì giao dịch vẫn còn, chỉ mất nhãn danh mục. Trong vận hành thường ngày, API chỉ xóa mềm nên hai "
      "cơ chế này ít khi chạy tới.")

    SUB("C. Sơ đồ lớp của từng phân hệ")
    P("Hình 4 cho thấy các lớp chính của cả hệ thống. Năm hình dưới đây vẽ riêng từng phân hệ với đủ View, Serializer, Service, Repository và Model. "
      "Quy ước: mũi tên liền là lớp này giữ hoặc gọi trực tiếp lớp kia, mũi tên đứt là phụ thuộc, tam giác rỗng là kế thừa; phương thức gạch chân là "
      "phương thức tĩnh hoặc phương thức lớp. View màu xanh dương, Serializer màu vàng, Service và Repository màu cam, lớp nền màu xanh ngọc.")
    P("Phân hệ xác thực và quản trị xoay quanh lớp UserAccount [Hình 13].")
    FIG(D / "hinh13_lop_xac_thuc.png", "Hình 13. Sơ đồ lớp phân hệ xác thực và quản trị", max_h=13.6)
    P("UserAccount kế thừa cùng lúc ba lớp: BaseModel cho khóa UUID và xóa mềm, AbstractBaseUser cho mật khẩu băm, PermissionsMixin cho quyền của "
      "Django. Lớp quản lý UserAccountManager đổi trường đăng nhập từ username sang email. StudentRegistrationSerializer là nơi kiểm tra đầu vào kỹ "
      "nhất: check_identity() tìm trùng email hoặc MSSV cả trong tài khoản đã xóa mềm, và được gọi lại lần nữa nếu hai người đăng ký cùng lúc. Hai View "
      "quản trị dùng quyền IsAdmin và làm việc trực tiếp với model, riêng AdminUserManagementAPIView còn đếm ví và giao dịch để lập thống kê. Đăng nhập "
      "dùng sẵn hai View của thư viện SimpleJWT.")
    P("Phân hệ ví tiền đi đủ chuỗi View, Service, Repository, Model, còn phần danh mục ở khung dưới thì đơn giản hơn [Hình 14].")
    FIG(D / "hinh14_lop_vi_danh_muc.png", "Hình 14. Sơ đồ lớp phân hệ ví tiền và danh mục", max_h=18.4)
    P("WalletService giữ hai repository: một để đọc và khóa ví, một để ghi biên lai chuyển tiền. Hàm get_user_wallet_by_id() "
      "nhận tham số for_update; khi bằng True, dòng ví bị khóa đến hết giao dịch, và truy vấn luôn lọc theo user_id nên "
      "không lấy được ví của người khác. Hai repository kế thừa BaseRepository nên không phải viết lại các hàm tạo, sửa, xóa mềm. Danh mục không ảnh "
      "hưởng tới số dư nên View gọi thẳng serializer và model; CategoryDetailAPIView chỉ tìm trong danh mục riêng, vì vậy sinh viên không sửa được danh "
      "mục dùng chung.")
    P("Phân hệ giao dịch và hóa đơn định kỳ có nhiều lớp phối hợp nhất, với TransactionService ở trung tâm [Hình 15].")
    FIG(D / "hinh15_lop_giao_dich.png", "Hình 15. Sơ đồ lớp phân hệ giao dịch và hóa đơn định kỳ", max_h=16.4)
    P("TransactionService giữ ba repository và BudgetService. Riêng bộ phát hiện bất thường được tạo mới ở mỗi lần ghi khoản chi vì cần ngày tham "
      "chiếu riêng. Serializer đánh dấu is_anomaly và anomaly_score là chỉ đọc, nên client không thể tự gỡ cờ. pay_recurring_bill() không tự trừ tiền mà gọi "
      "lại record_transaction(), nhờ đó quy tắc kiểm tra số dư chỉ nằm ở một chỗ. Serializer của giao dịch và của hóa đơn đều từ chối "
      "danh mục riêng của sinh viên khác. TransactionFilterSerializer kiểm tra các tham số lọc trước khi truy vấn, nên ngày hoặc số tiền "
      "sai kiểu nhận mã 400.")
    P("Phân hệ ngân sách tách việc tính số đã chi và việc quyết định cảnh báo vào hai service [Hình 16].")
    FIG(D / "hinh16_lop_ngan_sach.png", "Hình 16. Sơ đồ lớp phân hệ ngân sách và cảnh báo", max_h=17.6)
    P("BudgetService không cộng dồn số đã chi mà luôn tính lại từ bảng giao dịch. Hàm sync_budgets_on_expense() chạy khi có "
      "khoản chi mới và chỉ xét hạn mức tổng cùng hạn mức của danh mục đó; hàm recalculate_period_budgets() chạy khi sửa hoặc xóa và tính lại cả tháng, vì "
      "danh mục có thể đã đổi. Cả hai đều chuyển số trước và sau cho BudgetAlertService. Mỗi API "
      "dùng một serializer riêng, ví dụ API sửa chỉ nhận hạn mức và ngưỡng, không cho đổi tháng hay danh mục.")
    P("Với phân hệ phân tích, Hình 5 đã trình bày các mẫu thiết kế; hình sau bổ sung service điều phối, dữ liệu đầu vào và kết quả trả về "
      "[Hình 17].")
    FIG(D / "hinh17_lop_phan_tich.png", "Hình 17. Sơ đồ lớp chi tiết phân hệ phân tích và dự báo", max_h=18.8)
    P("AnalyticsService là nơi duy nhất nối dữ liệu với thuật toán: lấy bản ghi từ ba repository, tạo engine với tham số phù hợp rồi gọi analyze(). Mỗi "
      "engine trả về một lớp kết quả riêng, đều kế thừa AnalysisResult và là dataclass bất biến. EngineMeta đi kèm ghi phiên bản, phương pháp, tham số và "
      "cảnh báo, nên nhìn vào phản hồi API là biết con số được tính bằng cách nào. Service chỉ phụ thuộc vào giao diện ModelProvider, vì vậy khi "
      "kiểm thử có thể truyền vào một mô hình giả.")

    SUB("D. Luồng xử lý nghiệp vụ")
    P("Mọi yêu cầu có đăng nhập đều qua bước xác thực trước khi tới View [Hình 18].")
    FIG(D / "hinh18_tuan_tu_dang_nhap.png", "Hình 18. Sơ đồ tuần tự đăng nhập và xác thực yêu cầu", max_h=11.8)
    P("Token chỉ chứa định danh người dùng, không chứa quyền. Ở mỗi yêu cầu, hệ thống đọc lại tài khoản từ cơ sở dữ liệu, nên khi quản trị viên khóa tài "
      "khoản thì access token còn hạn cũng bị từ chối ngay. Mã 401 dùng khi chưa xác định được người gửi, mã 403 dùng khi đã biết là ai nhưng không đủ "
      "quyền, ví dụ sinh viên gọi API quản trị. Sau đó mọi truy vấn đều lọc theo user_id của người gửi; tài nguyên của sinh viên khác trả mã 404 thay vì "
      "403 để không lộ rằng tài nguyên đó tồn tại.")
    P("Chuyển tiền là thao tác duy nhất thay đổi hai ví cùng lúc, nên cả hai ví phải được khóa trước khi đọc số dư [Hình 19].")
    FIG(D / "hinh19_tuan_tu_chuyen_tien.png", "Hình 19. Sơ đồ tuần tự chuyển tiền giữa hai ví", max_h=8.9)
    P("Vì toàn bộ nằm trong một giao dịch cơ sở dữ liệu, nếu có lỗi sau khi đã trừ ví nguồn thì khoản trừ đó cũng "
      "bị hủy, tổng tiền hai ví trước và sau luôn bằng nhau. Biên lai được lưu với loại TRANSFER nên không bị tính vào chi tiêu khi phân tích và khi cộng "
      "hạn mức. Hai ví luôn được khóa theo thứ tự ID; nếu khóa theo chiều chuyển, hai lệnh A → B và B → A chạy cùng lúc sẽ chờ lẫn nhau "
      "(deadlock).")
    P("Thanh toán hóa đơn định kỳ phải chặn được việc trả hai lần trong cùng một kỳ [Hình 20].")
    FIG(D / "hinh20_luong_hoa_don.png", "Hình 20. Lưu đồ thanh toán hóa đơn định kỳ", max_h=9.6)
    P("Dòng hóa đơn bị khóa ngay từ đầu, nên khi sinh viên bấm hai lần liên tiếp, yêu cầu sau phải chờ và sẽ thấy hóa đơn đã được trả. Kỳ thanh toán tính "
      "theo giờ Việt Nam: chia số tháng cho 1, 3 hoặc 6 tùy hóa đơn theo tháng, quý hay học kỳ. Nếu ví không đủ tiền, ngoại lệ từ record_transaction() "
      "hủy cả giao dịch lẫn thay đổi trạng thái hóa đơn.")
    P("Việc quyết định có sinh cảnh báo hay không dựa trên mức sử dụng trước và sau khi hạn mức thay đổi [Hình 21].")
    FIG(D / "hinh21_luong_canh_bao.png", "Hình 21. Lưu đồ xét cảnh báo ngân sách", max_h=9.6)
    P("Hai điều kiện được xét độc lập, nên kết quả có thể là 0, 1 hoặc 2 cảnh báo. Ví dụ hạn mức 500.000 đ, ngưỡng 80%: chi từ 380.000 đ (76%) lên 430.000 đ "
      "(86%) sinh WARNING_80; chi tiếp lên 450.000 đ (90%) không sinh gì vì đã ở trên ngưỡng từ trước; chi lên 510.000 đ (102%) sinh CRITICAL. Nếu sinh "
      "viên xóa bớt khoản chi để tụt xuống dưới 80% rồi lại vượt, cảnh báo sẽ được gửi lại. Khi người dùng đổi ngưỡng, mức cũ được so với ngưỡng cũ.")

    SUB("E. Luồng phân tích và ví dụ tính tay")
    P("API sức khỏe tài chính phải dùng kết quả của dự báo ngày cạn ví, nên thể hiện rõ nhất cách service điều phối các engine [Hình 22].")
    FIG(D / "hinh22_tuan_tu_suc_khoe.png", "Hình 22. Sơ đồ tuần tự tính điểm sức khỏe tài chính", max_h=10)
    P("Hai engine không gọi lẫn nhau. AnalyticsService chạy BurnRateForecaster trước, lấy số ngày còn trụ rồi truyền vào FinancialHealthScorer, nhờ đó mỗi "
      "engine kiểm thử riêng được. SavingStrategy chọn lời khuyên theo mức rủi ro: SAFE giữ nguyên hạn mức chi mỗi ngày, hai mức còn lại giảm xuống còn 75%.")
    P("Ví dụ tính điểm cho ngày 15/11/2026: hạn mức tháng 4.500.000 đ, thu nhập 4.500.000 đ, đã chi 2.700.000 đ trong 20 giao "
      "dịch, trong đó 40% là chi không thiết yếu và 1 giao dịch bất thường; ví còn trụ được 10 ngày, tháng còn 16 ngày [Bảng 6].")
    TABLE(["Thành phần", "Giá trị đo", "Quy đổi ra điểm", "Trọng số", "Đóng góp"], [
        ("Tiến độ chi so với ngân sách", "2.700.000 / (4.500.000 × 15/30) = 1,2", "100 × (2 − 1,2) = 80", "30%", "24,00"),
        ("Số ngày ví còn trụ", "10 / 16 = 0,625", "0,625 × 100 = 62,5", "30%", "18,75"),
        ("Tỷ lệ chi thiết yếu", "không thiết yếu 40%", "100 × (70 − 40) / (70 − 30) = 75", "20%", "15,00"),
        ("Tỷ lệ giao dịch bất thường", "1 / 20 = 5%", "100 × (1 − 5/10) = 50", "10%", "5,00"),
        ("Dòng tiền", "(4,5 − 2,7) / 4,5 = 0,4, chặn trên ở 0,2", "(0,2 + 1) / 1,2 × 100 = 100", "10%", "10,00"),
        ("**Tổng**", "", "72,75, làm tròn 73: mức WARNING", "100%", "72,75"),
    ], widths=[3.7, 4.6, 4.5, 1.6, 1.6], caption="Bảng 6. Ví dụ tính điểm sức khỏe tài chính")
    P("Chạy FinancialHealthScorer với đúng dữ liệu này cho kết quả 73 điểm, mức WARNING, khớp với phép tính tay. Nếu sinh viên chưa đặt ngân sách, thành phần đầu "
      "tiên bị bỏ và trọng số các thành phần còn lại được chia lại để tổng vẫn bằng 100%, thay vì mặc định cho điểm tối đa.")
    P("Cách tính của BurnRateForecaster gồm các bước kiểm tra dữ liệu, chọn phương pháp rồi mới suy ra ngày [Hình 23].")
    FIG(D / "hinh23_luong_du_bao.png", "Hình 23. Lưu đồ dự báo ngày cạn ví", max_h=18.6)
    P("Ví dụ: sinh viên chi đều 50.000 đ mỗi ngày trong 30 ngày, số dư 1.000.000 đ và còn hóa đơn 450.000 đ chưa trả. Số dư khả dụng là 1.000.000 − 450.000 = "
      "550.000 đ, chia cho 50.000 đ được 11 ngày; tính từ 10/11/2026 thì ví cạn ngày 21/11/2026, trước cuối tháng nên bị xếp là nguy cấp. Nếu riêng ngày thứ 16 "
      "chi thêm 1.500.000 đ, trung bình tăng gấp đôi lên 100.000 đ/ngày và hồi quy tuyến tính cho 104.839 đ/ngày, còn Huber vẫn cho 50.000 đ/ngày. Đây là lý do "
      "nhóm chọn Huber.")
    P("SpendingAnomalyDetector chọn nhóm so sánh trước, sau đó mới xét điều kiện [Hình 24].")
    FIG(D / "hinh24_luong_bat_thuong.png", "Hình 24. Lưu đồ phát hiện khoản chi bất thường", max_h=17.0)
    P("Ví dụ với danh mục ăn uống có 8 khoản: 30, 35, 35, 40, 40, 45, 50 và 55 nghìn đồng. Trung vị là 40, độ lệch tuyệt đối sắp theo thứ tự là 0, 0, 5, 5, 5, 10, "
      "10, 15 nên MAD = 5; Q1 = 35, Q3 = 46,25, rào = 46,25 + 1,5 × 11,25 = 63,125 nghìn. Khoản chi mới 120.000 đ có M = 0,6745 × (120 − 40) / 5 = 10,79, vượt "
      "3,5, vượt rào và trên 100.000 đ nên bị gắn cờ. Khoản 95.000 đ có M = 7,42, cũng vượt rào, nhưng dưới 100.000 đ nên không bị gắn cờ; ngưỡng sàn này giúp sinh "
      "viên không bị làm phiền vì các khoản nhỏ.")

    SUB("F. Mã lỗi và ca kiểm thử tiêu biểu")
    P("Mọi lỗi đều đi qua custom_exception_handler nên có cùng một định dạng JSON gồm success, error_code, message và chi tiết từng trường [Bảng 7].")
    TABLE(["HTTP", "error_code", "Khi nào xảy ra"], [
        ("400", "validation_error", "Dữ liệu vào sai kiểu, thiếu trường, email ngoài miền UIT, khoảng ngày không hợp lệ."),
        ("400", "business_logic_error", "Vi phạm quy tắc nghiệp vụ: hai ví trùng nhau, hạn mức đã tồn tại, hóa đơn đã trả trong kỳ, xóa giao dịch chuyển ví."),
        ("400", "insufficient_balance", "Ví không đủ tiền để chi, chuyển hoặc trả hóa đơn."),
        ("401", "authentication_failed", "Thiếu token, token sai hoặc hết hạn, tài khoản bị khóa."),
        ("403", "permission_denied", "Sinh viên gọi API quản trị; quản trị viên khóa một quản trị viên khác."),
        ("404", "resource_not_found", "Bản ghi không tồn tại, đã xóa mềm hoặc thuộc sinh viên khác."),
        ("503", "model_unavailable", "Máy chủ chưa có tệp mô hình RandomForest."),
    ], widths=[1.4, 4.4, 10.2], caption="Bảng 7. Mã lỗi thống nhất của các API")
    P("Bảng 2 thống kê số ca kiểm thử theo nhóm. Bảng dưới trích 12 ca tiêu biểu để thấy dữ liệu vào và kết quả mong đợi cụ thể; cả 12 ca đều đạt [Bảng 8].")
    TABLE(["Tình huống", "Dữ liệu vào", "Kết quả mong đợi", "Tệp trong tests/"], TESTS, widths=[3.2, 4.6, 4.7, 3.5],
          caption="Bảng 8. Một số ca kiểm thử tiêu biểu", split=True)
