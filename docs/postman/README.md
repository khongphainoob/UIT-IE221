# W4.07 · Postman cho IE221

Import [Collection](IE221_Collection.json) và [Environment](IE221_Environment.json) vào Postman. Collection có 5 thư mục theo module và bao phủ đủ 49 cặp phương thức/đường dẫn trong OpenAPI của phiên bản đã kiểm tra, gồm các thao tác bổ sung và alias. Mỗi request có kiểm tra mã HTTP.

## Chạy demo trên dữ liệu seed

1. Chạy `python manage.py migrate`, `python manage.py seed_data` và `python manage.py runserver` tại thư mục dự án.
2. Chọn environment **IE221_Student_Expense_API_Local**. Giữ `base_url` mặc định nếu chạy trên cổng 8000. Nhập `student_password` trong Postman theo [hướng dẫn dữ liệu seed](../seed_data_guide.md). Các trường mật khẩu và token trong file export đều để trống.
3. Đặt `demo_mode` thành `true` và chạy toàn Collection qua **Run collection**. Bắt đầu từ request đầu tiên, Login JWT. Runner tự định tuyến qua 10 request rồi dừng ở Financial Health Score.
4. Xem kết quả của request **List Monthly Budgets**. Assertion kiểm tra đúng khoản chi **35.000 ₫**. Mỗi lượt Runner tạo ví và danh mục demo mới, rồi dùng ID trả về để ghi giao dịch và đặt ngân sách.

Luồng demo đi qua đăng nhập → refresh → tạo ví → tạo danh mục → ghi giao dịch → tạo và xem ngân sách → dự báo, bất thường và điểm sức khỏe. Login tự lưu access và refresh token. Refresh thay access token đang dùng và lưu refresh token mới nếu máy chủ trả về.

## Gửi request riêng lẻ

Đặt `demo_mode` thành `false`, gửi Login JWT, sau đó chọn request muốn kiểm tra. Các request tạo hoặc liệt kê sẽ lưu ID phù hợp khi có dữ liệu. Với thao tác theo ID, có thể chọn bản ghi bằng cách điền biến tương ứng. Chuyển ví cần hai ví khác nhau. Sao chép cần ngân sách tháng nguồn và tháng đích trống. Đăng ký dùng các biến `register_email`, `register_student_code` và `register_password`. Với API Admin, điền `admin_password` và gửi **Admin Login** để lấy token Admin riêng. Thao tác đổi trạng thái cần `student_id` của tài khoản demo.

## Chạy toàn bộ request

Dùng cơ sở dữ liệu demo mới seed để tháng đích của lệnh sao chép còn trống. Đặt `demo_mode=false`, nhập mật khẩu Student và Admin, rồi điền email UIT, MSSV 8 chữ số và mật khẩu cho một tài khoản đăng ký mới. Chạy toàn Collection từ Login JWT.

Runner đăng nhập Admin trước khi gọi API Admin và lấy ID của tài khoản vừa đăng ký cho bước đổi trạng thái. Hai bước thử xóa ví và danh mục tự tạo bản ghi riêng để các bước sau vẫn dùng được ví và danh mục của luồng chính. Lần chạy toàn bộ có thay đổi dữ liệu demo, nên dùng DB seed riêng khi cần lặp lại.

Nếu đăng ký thất bại, Runner xóa mã sinh viên cũ khỏi môi trường và dừng trước khi đổi trạng thái tài khoản.

Để sửa hoặc xóa ngân sách mẫu, chạy các bước 23 → 22 → 24 hoặc DELETE Budget trong cùng một lượt Runner. Bước 22 chỉ xác nhận khi danh sách có đúng một ngân sách khớp cả ID vừa tạo và danh mục. Nếu không khớp, Runner dừng trước khi sửa hoặc xóa. Gửi riêng bước sửa hoặc xóa sẽ bị bỏ qua khi chưa xác nhận ID trong lượt chạy.

Trên SQLite seed riêng, toàn bộ 52 request đạt 57 kiểm tra. Chạy demo hai lượt liên tiếp đạt 20 request và 28 kiểm tra.
