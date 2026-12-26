# Kịch bản bảo vệ đồ án: 8 phút thuyết trình + 8 phút demo

Dùng cho cả nhóm luyện trước ngày báo cáo. Kịch bản khớp với 14 slide trong `bao_cao/Nhom05_Slide.pptx` và bộ Postman `postman/IE221_Demo_Collection.json` (29 request, bấm Send từ trên xuống).

Tên gọi tắt: **Trương Hoàng** (Trương Huy Hoàng), **Nhật Huy** (Phạm Nguyễn Nhật Huy), **Lê Hoàng** (Lê Huy Hoàng). Mỗi người nói đúng phần mình được phân công nên khi thầy hỏi sâu vẫn trả lời được.

---

## 1. Chuẩn bị

### Tối hôm trước

- [ ] Chạy thử trọn kịch bản một lần, bấm giờ.
- [ ] Import `postman/IE221_Demo_Collection.json` vào Postman. Không cần Environment.
- [ ] Mở Docker Desktop một lần để chắc chắn container chạy được trên máy sẽ mang đi.
- [ ] Sạc pin, mang dây HDMI hoặc đầu chuyển. Cả nhóm dùng **một laptop**.

### 15 phút trước giờ báo cáo

```powershell
docker compose up -d db
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_data --reset
.\.venv\Scripts\python.exe manage.py shell -c "from django.db import connection; print(connection.vendor)"
.\.venv\Scripts\python.exe manage.py runserver
```

- [ ] Lệnh thứ tư phải in ra `postgresql`. Nếu in `sqlite` thì server đã tự chuyển sang SQLite: demo vẫn chạy, trừ phần chi đồng thời ở bước E.
- [ ] Phải chạy `seed_data --reset` **đúng ngày báo cáo**, vì dữ liệu mẫu lùi 60 ngày tính từ lúc seed. Seed từ tuần trước thì dự báo sẽ lệch.
- [ ] Mở sẵn: file Word báo cáo, slide, VS Code nền sáng, Postman, trang `http://127.0.0.1:8000/dashboard/`, một terminal trống.
- [ ] Trong VS Code mở sẵn 3 tab: `transaction_service.py` (dòng 49), `base_analyzer.py` (dòng 84), `burn_rate_engine.py` (dòng 388).
- [ ] Swagger UI tải giao diện từ internet. Phòng không có mạng thì dùng Postman, không cần mạng.

---

## 2. Thuyết trình 8 phút

| Slide | Người nói | Giây | Ý phải nói được |
| :-: | :-- | :-: | :-- |
| 1. Bìa | Trương Hoàng | 20 | Chào thầy, tên đề tài, ba thành viên. |
| 2. Nội dung | Trương Hoàng | 15 | Sáu phần theo đúng sáu mục của báo cáo, sau đó demo. |
| 3. Giới thiệu | Trương Hoàng | 45 | Sinh viên thường biết hết tiền khi ví đã cạn. Hệ thống ghi thu chi, dự báo ngày cạn ví, cảnh báo khoản chi lạ. 7 bảng, 22 chức năng, 41 API, 212 ca kiểm thử. |
| 4. CSDL | Lê Hoàng | 60 | Khóa UUID và xóa mềm. Ràng buộc CHECK, UNIQUE nằm trong CSDL. Bốn bảng đạt 3NF, ba bảng giữ `user_id` có chủ đích nên ở 2NF. |
| 5. Chức năng | Nhật Huy | 30 | Hai loại người dùng, năm phân hệ, 41 API có tài liệu trên Swagger. |
| 6. Bài toán phân tích | Trương Hoàng | 65 | Xem mục 5 bên dưới. Nhấn: phương pháp nào cũng tính tay lại được. |
| 7. Kiểm thử | Trương Hoàng | 45 | 212 ca đạt. Bắt đủ 18/18 khoản bất thường, 2 báo nhầm. Nói luôn: dữ liệu đánh giá do nhóm mô phỏng. |
| 8. Kiến trúc | Nhật Huy | 45 | View kiểm tra quyền, Service giữ nghiệp vụ, Repository truy vấn, Engine là Python thuần. |
| 9. Sơ đồ lớp | Nhật Huy | 50 | Template Method, Strategy, Singleton. Mỗi mẫu nói một câu "để làm gì". |
| 10. Hài lòng nhất | Lê Hoàng | 70 | Xem mục 4 bên dưới. Đây là slide quan trọng nhất. |
| 11. Triển khai | Trương Hoàng | 20 | Hai container, mô hình huấn luyện riêng, web chỉ đọc file. |
| 12. Kết luận | Trương Hoàng | 15 | Đạt được gì, hạn chế gì. |
| | **Tổng** | **480** | |

Slide 13 chuyển sang demo, slide 14 để màn hình khi hỏi đáp. Lời nói đầy đủ nằm trong phần ghi chú của từng slide.

**Nếu bị giục giờ:** bỏ slide 2, slide 5 và slide 11. Không bỏ slide 10.

---

## 3. Demo 8 phút

Mạch kể: một sinh viên mới tạo tài khoản, chi tiền, bị cảnh báo; sau đó xem một sinh viên đã có 60 ngày dữ liệu để thấy phần dự báo. Số in đậm là request nên giữ; số còn lại bỏ được nếu thiếu giờ, trừ khi cột ghi chú nói khác.

### A. Đăng ký và chuẩn bị · Nhật Huy · 1 phút 45

| Request | Kết quả | Câu nói |
| :-- | :-- | :-- |
| **01** Đăng ký | 201, `role: STUDENT` | "Trong body em cố gửi `role: ADMIN`. Hệ thống vẫn tạo sinh viên, vì `role` là trường chỉ đọc. Phản hồi cũng không trả mật khẩu." |
| **02** Đăng ký gmail | 400 | "Chỉ nhận email trường." |
| **03** Đăng nhập | 200, JWT | "Access token sống 2 giờ, refresh token 7 ngày. Từ đây mọi request đều gửi kèm token." |
| **04**, 05 Tạo ví | 201 | "Ví tiền mặt 2 triệu, ví MoMo 500 nghìn." Bỏ 05 thì bỏ luôn 13. |
| **06** Danh mục | 200 | Bấm để lấy mã danh mục Ăn uống, không cần nói. |
| **07** Ngân sách | 201 | "Ăn uống tháng này 500 nghìn, cảnh báo khi dùng tới 80%." |

### B. Chức năng hài lòng nhất · Lê Hoàng · 2 phút

| Request | Kết quả | Câu nói |
| :-- | :-- | :-- |
| **08** Chi 350.000 đ | 201 | "Mới 70% ngân sách nên chưa cảnh báo." |
| **09** Chi 60.000 đ | 201 | "Lên 410 nghìn, tức 82%." |
| **10** Cảnh báo | `WARNING_80`, 82.0% | "Cảnh báo sinh ra ngay trong giao dịch vừa rồi. Chi tiếp mà vẫn trên 80% thì không báo lặp lại." |
| **11** Chi 5.000.000 đ | 400 `insufficient_balance` | "Ví còn 1 triệu 590, không đủ." |
| **12** Xem ví | 1.590.000 đ | "Số dư không đổi. Lỗi giữa chừng thì hủy hết." |
| 13 Chuyển ví | 1.390.000 và 700.000 | "Trừ ví này, cộng ví kia trong cùng một giao dịch." |

Sau request 12, chuyển sang VS Code mở `record_transaction` và chỉ 4 chỗ theo mục 4 (khoảng 40 giây).

### C. Phân tích và dự báo · Trương Hoàng · 2 phút 15

| Request | Kết quả | Câu nói |
| :-- | :-- | :-- |
| **14** Dự báo cho tài khoản mới | `INSUFFICIENT_DATA` | "Mới một ngày dữ liệu nên hệ thống nói thẳng là chưa đủ, không đoán bừa. Cần ít nhất 7 ngày." |
| **15**, **16** | 200 | Đăng nhập sinh viên 24520001 và lấy ví. Bắt buộc bấm vì các bước sau dùng tới. |
| **17** Dự báo | 142.168 đ/ngày, còn 28 ngày | "Nhìn `method_comparison`: trung bình cộng 283 nghìn, Huber 142 nghìn. **Nhớ hai số này.**" |
| **18** Chi 1.500.000 đ | `is_anomaly: true` | "Một bữa liên hoan 1 triệu rưỡi. Bị gắn cờ ngay lúc ghi." |
| **19** Cảnh báo | gấp 38,5 lần trung vị | "Cảnh báo ghi rõ lý do bằng tiếng Việt: gấp 38,5 lần mức ăn uống thường ngày." |
| **20** Dự báo lại | xem bảng dưới | "Trung bình cộng nhảy thêm 50 nghìn. Huber đứng yên. Số ngày còn lại giảm vì tiền thật sự ít đi." |
| 21 Điểm sức khỏe | 45/100, 5 thành phần | "Năm thành phần có trọng số, cộng lại ra đúng điểm. Đây là công thức, không phải học máy." |
| 22 Xóa khoản chi | 200 | "Xóa mềm, hoàn tiền vào ví, tính lại ngân sách." Nên bấm để trả dữ liệu về ban đầu. |
| 23 Xuất Excel | file `.xlsx` | Bấm mũi tên cạnh Send, chọn **Send and Download** để mở file. |

Số đo thật khi chạy thử ngày 26/12/2026:

| Tốc độ chi (đ/ngày) | Trước (17) | Sau khoản 1,5 triệu (20) | Thay đổi |
| :-- | --: | --: | --: |
| Trung bình cộng | 283.733 | 333.733 | +50.000 |
| Trung bình trượt EWM | 720.092 | 1.095.092 | +375.000 |
| Hồi quy tuyến tính | 465.159 | 655.482 | +190.323 |
| **HuberRegressor** | **142.168** | **142.168** | **0** |
| Số ngày còn trụ | 28 | 17 | số dư giảm 1,5 triệu |

> Số có thể khác tùy ngày và giờ chạy `seed_data`. Khi demo hãy **đọc số trên màn hình**, đừng đọc thuộc. Tập trước bằng chính lần seed hôm đó.

Kết thúc phần này mở `http://127.0.0.1:8000/dashboard/?student=24520004`: sinh viên này sắp cạn ví, điểm thấp, để thấy cùng một engine phục vụ cả API lẫn trang web.

### D. Phân quyền · Nhật Huy · 1 phút

| Request | Kết quả | Câu nói |
| :-- | :-- | :-- |
| **24** Không token | 401 | "Chưa xác thực." |
| **25** Xem ví người khác | 404 | "Dùng token của em, mã ví của người khác. Trả 404 chứ không 403, để không lộ là ví đó có tồn tại." |
| **26** Gọi API admin | 403 | "Đã đăng nhập nhưng không đủ quyền." |
| **27**, **28** Admin khóa tài khoản | `is_active: false` | "Quản trị viên khóa tài khoản vừa tạo." |
| **29** Dùng lại token cũ | 401 | "Token chưa hết hạn nhưng vô hiệu ngay, vì mỗi request đều kiểm tra lại tài khoản." |

### E. Kiểm chứng trên terminal · Trương Hoàng · 1 phút

```powershell
.\.venv\Scripts\python.exe scripts/demo_concurrency.py
.\.venv\Scripts\python.exe -m pytest tests/engines -q
```

- Lệnh 1 gửi hai khoản chi 1 triệu **cùng lúc** vào ví 1,5 triệu, lặp 5 vòng. Vòng nào cũng một thành công, một bị từ chối, còn 500.000 đ. **Chỉ chạy trên PostgreSQL**: SQLite không khóa theo dòng nên yêu cầu thứ hai trả 500.
- Lệnh 2 chạy 85 ca kiểm thử engine trong khoảng 3 giây, không cần CSDL. Toàn bộ 212 ca mất 2–3 phút nên **không chạy trên lớp**, chỉ ảnh Hình 15 trong báo cáo.

---

## 4. Chức năng hài lòng nhất: ghi nhận một khoản chi

Báo cáo và slide đều chọn `POST /api/v1/transactions/` (FR-09), nên khi thầy hỏi "chức năng nào ưng ý nhất" cả ba người trả lời giống nhau.

**Vì sao chọn.** Người dùng chỉ thấy một nút "thêm khoản chi", nhưng phía sau là chỗ mọi phần của hệ thống gặp nhau: ví, ngân sách, cảnh báo và thuật toán phân tích. Sai ở đây là sai tiền. Đây cũng là chỗ thấy rõ nhất kiến trúc tầng, giao dịch CSDL và lập trình hướng đối tượng cùng làm việc.

Mở `apps/finance/services/transaction_service.py`, hàm `record_transaction`:

| Dòng | Việc làm | Nếu không làm thì sao |
| :-: | :-- | :-- |
| 48 | `@transaction.atomic` bọc cả hàm | Lỗi giữa chừng: ví đã trừ mà không có giao dịch. |
| 72 | Khóa dòng ví bằng `select_for_update` | Hai yêu cầu cùng lúc đều thấy đủ tiền và cùng trừ. |
| 82 | Kiểm tra số dư **sau khi** đã khóa | Kiểm tra trước khi khóa thì số dư đọc được có thể đã cũ. |
| 108 | Xét bất thường **trước khi** lưu | Khoản chi mới lẫn vào dữ liệu và kéo lệch mốc so sánh của chính nó. |
| 117–130 | Trừ ví rồi lưu giao dịch | |
| 132 | Tính lại ngân sách, sinh cảnh báo khi vừa vượt ngưỡng | Cảnh báo lặp lại ở mọi khoản chi sau đó. |

Lớp bảo vệ cuối nằm ngay trong CSDL: ràng buộc CHECK không cho số dư ví âm, kể cả khi tầng ứng dụng có lỗi.

**Câu chốt:** "Một request, bốn việc, cùng thành công hoặc cùng hủy. Em chứng minh được bằng cách gửi hai khoản chi cùng lúc."

---

## 5. Trình bày engine phân tích

### Luồng chung, nói trong 30 giây

```text
View (kiểm tra quyền, tham số)
  → AnalyticsService (lấy dữ liệu của đúng user_id qua Repository)
    → Engine.analyze()
        1. validate_transactions   dữ liệu hỏng thì báo lỗi, không tính
        2. preprocess              đổi sang giờ Việt Nam, tách khoản cố định
        3. has_enough_data         thiếu thì trả INSUFFICIENT_DATA
        4. compute                 tính kết quả
  → JSON hoặc trang dashboard
```

`analyze()` nằm ở lớp cha `BaseFinancialAnalyzer` và được đánh dấu `@final`. Bốn engine con chỉ viết phần riêng của mình, không engine nào bỏ qua được bước kiểm tra. Đó là mẫu Template Method.

Engine không import Django. Có một ca kiểm thử đọc mã nguồn để bảo đảm điều này, nên kiểm thử engine chỉ mất vài giây.

### Bài toán 1: ngày cạn ví

- **Cách tính:** gom chi theo ngày, ngày không chi tính là 0, bỏ khoản cố định như tiền phòng. Hồi quy Huber trên chuỗi 30 ngày cho ra tốc độ chi. Số ngày còn trụ = số dư khả dụng ÷ tốc độ chi, làm tròn xuống.
- **Tính tay:** 4.000.000 ÷ 142.168 = 28,1 → 28 ngày. Sau khi chi 1,5 triệu: 2.500.000 ÷ 142.168 = 17,6 → 17 ngày.
- **Vì sao Huber:** điểm lệch quá xa chỉ bị phạt tuyến tính thay vì bình phương, nên một ngày mua laptop không kéo cả đường xu hướng.
- **Bằng chứng:** sai số thấp nhất ở 4/6 sinh viên. Nói thật: trung bình 282.184 so với EWM 282.438 đ/ngày, gần như bằng nhau. Ưu điểm chính là ổn định trước khoản chi đột biến, như vừa thấy ở demo.

### Bài toán 2: khoản chi bất thường

- **Cách tính:** so với chính các khoản cùng danh mục của sinh viên đó. Gắn cờ khi thỏa **cả ba**: M ≥ 3,5; vượt Q3 + 1,5 × IQR; từ 100.000 đ trở lên.
- **Tính tay (request 18):** trung vị ăn uống 39.000 đ, MAD 9.000 đ.
  M = 0,6745 × (1.500.000 − 39.000) ÷ 9.000 = **109,5**, vượt xa 3,5. Rào IQR là 76.000 đ.
- **Vì sao không dùng Z-score thường:** trung bình và độ lệch chuẩn bị chính khoản bất thường kéo lên, làm nó trông "bình thường" hơn. Trung vị và MAD thì không.
- **Bằng chứng:** 18/18 khoản gài sẵn, 2 báo nhầm. Precision 0,90, recall 1,00, F1 0,95.

### Bài toán 3: điểm sức khỏe

| Thành phần | Trọng số | Request 21 |
| :-- | :-: | --: |
| Tiến độ ngân sách | 30% | 0,00 |
| Số ngày còn trụ | 30% | 30,00 |
| Tỷ trọng chi không thiết yếu | 20% | 8,94 |
| Tỷ lệ bất thường | 10% | 5,51 |
| Dòng tiền | 10% | 0,62 |
| **Tổng** | | **45,07 → 45** |

Từ 75 là SAFE, 50–74 là WARNING, dưới 50 là HIGH_RISK. Thiếu dữ liệu ở thành phần nào thì bỏ thành phần đó và chia lại trọng số.

### Bài toán 4: tín hiệu RandomForest

Huấn luyện trên 682 khoản vay thật của ngân hàng Séc (bộ Berka), 9 đặc trưng dạng tỷ lệ nên không phụ thuộc loại tiền. ROC-AUC 0,807 so với 0,741 của Logistic Regression. Chỉ để tham khảo, không quyết định điểm sức khỏe.

**Thầy bảo mở phần train:** mở `scripts/research/train_risk_berka.ipynb` trong VS Code. Kết quả đã lưu sẵn, chỉ cần cuộn, không cần chạy lại (chạy lại mất khoảng 2 phút và cần dữ liệu Berka).

| Thầy hỏi | Mở mục | Nói |
| :-- | :-: | :-- |
| Dữ liệu gì, nhãn gì? | 1 | "682 khoản vay thật, 76 khoản vỡ nợ." |
| Đặc trưng nào? | 2 | "Chín tỷ lệ. Nhóm vỡ nợ có số dư thấp nhất bằng nửa tháng thu nhập, nhóm trả tốt bằng một tháng." |
| Sao chọn RandomForest? | 3 | "So bốn cách trên cùng 50 lần chia, RandomForest cao nhất: 0,807." |
| Tham số, ngưỡng ở đâu ra? | 4 | "Tham số đặt trước, không dò tự động. Ngưỡng lấy từ dự đoán trên phần dữ liệu mô hình chưa học." |
| Trọng số đâu? | 5 | "RandomForest không có trọng số như mạng nơ-ron. Nó gồm 400 cây, 25.094 nút, mỗi nút là một ngưỡng chia. Kèm theo là độ quan trọng của từng đặc trưng." |
| Có đúng mô hình đang chạy không? | 6 | "Train lại rồi so với file `.joblib` trong API: dự đoán trùng nhau trên cả 682 khoản vay." |

---

## 6. Câu hỏi thầy có thể hỏi

### Đăng ký, đăng nhập, phân quyền · Nhật Huy

**Mật khẩu lưu thế nào?** Băm bằng PBKDF2 của Django qua `set_password`, không lưu bản gốc. Mật khẩu ngắn, phổ biến hoặc toàn số bị từ chối ngay lúc đăng ký.

**401, 403, 404 khác nhau thế nào?** 401 là chưa biết bạn là ai. 403 là biết rồi nhưng không đủ quyền. 404 dùng khi xem dữ liệu người khác, để không lộ là dữ liệu đó tồn tại.

**Sao sinh viên không xem được ví người khác dù biết mã?** `user_id` lấy từ token, không lấy từ request. Repository luôn lọc theo `user_id` đó.

**JWT khác session thế nào? Bị lộ token thì sao?** Server không lưu phiên. Lộ token thì kẻ gian dùng được tới khi hết 2 giờ, nên access token để ngắn hạn. Quản trị viên khóa tài khoản thì token vô hiệu ngay.

**Email và MSSV có bắt buộc khớp nhau không?** Chưa. Hệ thống chỉ kiểm tra tên miền email và MSSV đủ 8 số. Muốn chắc phải gửi mã xác nhận về email, nhóm chưa làm.

### Cơ sở dữ liệu, giao dịch · Lê Hoàng

**CSDL đạt chuẩn mấy?** Bảy bảng đều đạt 2NF. Bốn bảng tài khoản, ví, danh mục, hạn mức đạt 3NF. Giao dịch, hóa đơn, cảnh báo giữ thêm `user_id` dù suy ra được qua ví, để lọc theo chủ sở hữu nhanh và vẫn biết bản ghi của ai khi ví bị xóa. Nhóm đối chiếu dữ liệu mẫu: 0 bản ghi lệch.

**Hai người cùng trừ một ví thì sao?** Yêu cầu sau phải chờ yêu cầu trước xong mới đọc được số dư. Chạy `scripts/demo_concurrency.py` để thấy.

**Sao dùng Decimal?** Float cộng `0,1 + 0,2` ra `0,30000000000000004`. Tiền không được sai như vậy. Engine đổi sang float để thống kê nhưng không ghi tiền vào CSDL.

**Xóa giao dịch thì sao?** Xóa mềm bằng cờ `is_deleted`, hoàn tiền vào ví và tính lại ngân sách tháng đó.

**Sao giao dịch chuyển ví không cho xóa hay sửa số tiền?** Bản ghi chuyển ví chỉ lưu ví nguồn, sửa sẽ làm lệch ví đích. Muốn hoàn thì chuyển ngược lại.

**Nhập ngày tương lai được không?** Hiện được. Engine bỏ qua giao dịch sau ngày đang xét nên dự báo không sai, nhưng số dư ví bị trừ ngay. Đây là điểm nên chặn thêm.

### Kiến trúc, Python · Nhật Huy, Trương Hoàng

**Đây là MVT hay MVC?** MVT. Service, Repository và Engine là phần tách ra từ tầng Model, vì để hết trong View thì View vừa dài vừa khó kiểm thử.

**Có chỗ nào không theo tầng không?** Có. API hồ sơ, quản trị, danh mục và thông tin hóa đơn xử lý ngay trong View vì chỉ đọc hoặc sửa một bảng. Mọi thao tác đổi số dư đều qua Service.

**Bốn tính chất OOP nằm ở đâu?** Trừu tượng: `BaseFinancialAnalyzer(ABC)`. Kế thừa: 7 model kế thừa `BaseModel`, 4 engine kế thừa lớp trên. Đóng gói: cấu hình engine để ở thuộc tính `_…`, chỉ đọc qua `@property`. Đa hình: `CSVReportExporter` và `ExcelReportExporter` cùng có `generate()` nhưng ra hai loại file.

**Swagger hiện 49 mà báo cáo ghi 41?** Tám thao tác dư gồm bốn đường dẫn cũ đã ngừng dùng và bốn bí danh giữ để tương thích ngược, nhóm không tính.

### Phân tích · Trương Hoàng

**Dữ liệu ở đâu ra?** 1.025 giao dịch do nhóm sinh mô phỏng 6 sinh viên trong 60 ngày. Vì vậy số đo trên đó chứng minh thuật toán chạy đúng thiết kế, chưa chứng minh đúng với sinh viên thật.

**Sao RandomForest nói SAFE mà điểm sức khỏe lại HIGH_RISK?** Hai thứ đo khác nhau. Điểm sức khỏe chấm riêng tháng này: chi vượt ngân sách nhiều nên thấp. RandomForest nhìn số dư và dòng tiền theo mẫu khách vay ngân hàng: ví còn 4 triệu nên rủi ro thấp. Vì vậy nhóm chỉ để mô hình làm tín hiệu tham khảo.

**Chi thêm 1,5 triệu mà điểm sức khỏe không giảm, còn tăng từ 44 lên 45?** Đúng, và đây là hạn chế của công thức. Điểm ngân sách đã chạm đáy 0 nên không giảm thêm, trong khi ăn uống là khoản thiết yếu nên tỷ trọng không thiết yếu giảm xuống. Khoản này vẫn bị phần phát hiện bất thường bắt được.

**Sao không dùng ARIMA hay LSTM?** Mỗi người chỉ có khoảng 30 điểm dữ liệu, quá ít cho các mô hình đó. Phương pháp đơn giản đủ dùng và giải thích được.

**Dự báo được Tết hay kỳ đóng học phí không?** Không. 30 ngày không đủ để học mùa vụ. Khoản biết trước nên khai báo thành hóa đơn định kỳ.

### Câu hỏi chung · ai cũng phải trả lời được

**Phần nào em làm?** Trả lời theo bảng phân công trong báo cáo, rồi mở đúng file của mình.

**Có dùng công cụ AI không?** Trả lời đúng sự thật: dùng công cụ nào, cho việc gì, và nhóm kiểm tra lại ra sao. Repo GitHub có tài liệu nhắc đến công cụ AI, nên nói "không" sẽ mất điểm hơn nhiều so với nói thật. Điều quan trọng là mở file nào của mình cũng giải thích được.

**Hạn chế lớn nhất?** Dữ liệu do nhóm mô phỏng, giao dịch phải nhập tay, dashboard chưa yêu cầu đăng nhập và chưa có biểu đồ.

---

## 7. Khi có sự cố

| Tình huống | Xử lý |
| :-- | :-- |
| Docker không lên | Chạy tiếp, hệ thống tự dùng SQLite. Bỏ lệnh `demo_concurrency.py`, giải thích khóa dòng trên code. |
| Swagger trắng trang | Mất mạng. Dùng Postman. |
| Postman báo 401 giữa chừng | Token hết hạn hoặc bấm nhảy bước. Bấm lại request 03 (tài khoản mới) hoặc 15 (sinh viên mẫu). |
| Request 18 không ra bất thường | Chưa `seed_data --reset` hoặc nhảy qua 15, 16. |
| Lỡ bấm lại từ đầu | Không sao, mỗi lần request 01 tạo một MSSV mới. |
| Hỏng hết | Mở báo cáo: Bảng 4 là kịch bản demo, Hình 8 đến Hình 15 là ảnh chạy thật. |
