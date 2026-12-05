# Bộ Câu Hỏi Hiểu Sâu — Module 5 Analytics Engine

> **Dùng cho**: cả nhóm IE221 tự kiểm tra trước demo và vấn đáp; Gemini/Claude dùng để soát lại code.
> **Nguyên tắc**: code chạy được mà không trả lời được các câu dưới đây thì **chưa được coi là hiểu**.
> **Trạng thái đáp án**: soạn ngày 26/11/2026 từ [analytics_engine_plan_w4.md](analytics_engine_plan_w4.md), với các con số đã chạy kiểm chứng. Sau mỗi pha code, người code (Gemini) phải sửa đáp án cho khớp code thật và thêm dẫn chứng `file:dòng`.

---

## 0. Đặt câu hỏi thế nào cho đúng (phương pháp có nghiên cứu)

Bộ câu hỏi dựa trên 5 khung đã được dùng trong giảng dạy lập trình và tư duy phản biện:

| Khung | Ý chính | Áp dụng ở đây |
| :-- | :-- | :-- |
| **Block Model** (Schulte, 2008) | Hiểu một đoạn code gồm 3 chiều: **Text** (code viết gì), **Execution** (khi chạy thì dữ liệu đi thế nào), **Function** (để làm gì). Có 4 cấp độ: Atom (câu lệnh) → Block (khối) → Relation (quan hệ giữa các khối) → Macro (cả chương trình) | Mỗi phần đều có câu hỏi ở cả 3 chiều. Một nghiên cứu về câu hỏi trên chính code của người học cho thấy câu về Text đạt trên 80% trả lời đúng, nhưng câu về **Execution chỉ dưới 50%**. Vì vậy bộ này **ưu tiên câu hỏi thực thi và dự đoán output** |
| **PRIMM** (Sentance, 2017–2019) | Predict → Run → Investigate → Modify → Make: **đoán output trước** khi chạy, rồi mới chạy, lần vết, sửa nhỏ, cuối cùng tự viết | Câu loại **[Dự đoán]** và bài tập ở mục 3 |
| **Bloom sửa đổi** (Anderson & Krathwohl, 2001) | 6 mức: Nhớ → Hiểu → Vận dụng → Phân tích → Đánh giá → Sáng tạo | Mỗi phần có câu từ mức Hiểu đến mức Đánh giá (phản biện) |
| **6 loại câu hỏi Socratic** (Paul & Elder) | Làm rõ · Soi giả định · Đòi bằng chứng · Góc nhìn khác · Hệ quả · Hỏi về chính câu hỏi | Câu **[Phản biện]**, mô phỏng giảng viên vấn đáp |
| **5 Whys** | Hỏi "vì sao" liên tiếp để chạm tới lý do gốc của một quyết định | Câu **[Thiết kế]**: vì sao chọn A mà không chọn B |

**Nhãn loại câu hỏi**:

| Nhãn | Hỏi về | Chiều trong Block Model |
| :-- | :-- | :-- |
| **[Logic]** | Thuật toán, công thức, lập luận | Function / Execution |
| **[Thực thi]** | Khi chạy thì từng bước làm gì, dữ liệu biến đổi ra sao | Execution |
| **[Mục đích]** | Đoạn code này tồn tại để giải quyết vấn đề gì | Function |
| **[Kỹ thuật]** | Tính năng Python / thư viện, cơ chế bên dưới | Text / Execution |
| **[Thiết kế]** | Vì sao chọn cách này, đánh đổi là gì | Function (Macro) |
| **[Biên]** | Điều gì xảy ra với input lạ, rỗng, sai | Execution |
| **[Dự đoán]** | Cho input cụ thể, output chính xác là gì | Execution |
| **[Phản biện]** | Giảng viên chất vấn | Function (Macro) |

**Tiêu chuẩn "đã hiểu một phần"**: trả lời đúng mà **không nhìn code** ít nhất 1 câu [Thực thi], 1 câu [Mục đích], 1 câu [Biên], 1 câu [Dự đoán] và 1 câu [Phản biện] của phần đó; đồng thời tự giải thích phần đó trong 2 phút.

---

## 1. Mẫu prompt để hỏi AI (Gemini/Claude) mà **học được**, không chỉ chép

Mỗi mẫu đều kết thúc bằng yêu cầu AI **không đưa đáp án trước** khi bạn trả lời, nếu mục tiêu là luyện tập.

| # | Mục đích | Prompt mẫu |
| :-: | :-- | :-- |
| P1 | Hiểu 3 tầng | "Giải thích hàm `<tên>` trong `<file>` theo Block Model: (1) Text — từng câu lệnh viết gì; (2) Execution — lấy input `<ví dụ cụ thể>`, đi từng bước và in giá trị biến sau mỗi bước dưới dạng bảng; (3) Function — hàm này giải quyết vấn đề nghiệp vụ nào, nếu bỏ đi thì hỏng gì." |
| P2 | Lần vết (trace) | "Với input `<...>`, hãy lần vết `<hàm>` và lập bảng: bước / dòng code / biến thay đổi / giá trị. Dừng ở mỗi nhánh `if` và nói vì sao rẽ nhánh đó." |
| P3 | Luyện dự đoán (PRIMM) | "Cho tôi 3 input cho `<hàm>`, từ dễ đến khó, có 1 input là trường hợp biên. **Đừng nói output.** Chờ tôi đoán, sau đó chấm và giải thích chỗ tôi đoán sai." |
| P4 | Giảng viên vấn đáp | "Đóng vai giảng viên IE221 vấn đáp phần `<phần>`. Hỏi tôi lần lượt 5 câu, độ khó tăng dần, gồm ít nhất 1 câu soi giả định và 1 câu hỏi về hệ quả. Hỏi từng câu một, chờ tôi trả lời, chấm thang 10 và chỉ ra chỗ thiếu." |
| P5 | So sánh phương án (5 Whys) | "Vì sao `<phần>` dùng `<A>` mà không dùng `<B>`? Liệt kê đánh đổi theo bảng (độ chính xác, khả năng giải thích, chi phí, phụ thuộc thư viện). Khi nào `<B>` tốt hơn? Hỏi 'vì sao' thêm 3 lần cho tới khi chạm lý do gốc." |
| P6 | Phá code | "Đưa ra 5 input làm `<hàm>` cho kết quả sai, ném lỗi hoặc chạy chậm. Với mỗi input, để tôi đoán trước code xử lý thế nào, sau đó mới nói code thật làm gì và test nào bảo vệ trường hợp đó." |
| P7 | Sửa nhỏ (Modify) | "Giao cho tôi một thay đổi nhỏ trong `<phần>` (ví dụ đổi ngưỡng 3,5 thành 2,5). Hỏi tôi: test nào sẽ đỏ, vì sao, và output demo đổi thế nào. Sau đó chạy test để kiểm chứng." |
| P8 | Giảng lại (teach-back) | "Tôi sẽ giải thích `<phần>` bằng lời của mình. Hãy chỉ ra chỗ sai, chỗ mơ hồ và chỗ tôi bỏ qua trường hợp biên. Không viết lại hộ tôi." |

> **Cảnh báo**: AI có thể sai một cách rất tự tin. Chính plan của dự án này từng sai 2 chỗ (giới hạn z-score theo `ddof`, và Huber trên chuỗi lũy kế). Cả hai chỉ lộ ra khi **chạy code tính số thật** (xem Q10.6). Luôn kiểm chứng bằng lệnh chạy.

---

## 2. Câu hỏi theo từng phần

Bấm "Đáp án" để mở phần đáp án. Hãy tự trả lời trước khi mở.

### 2.1. Kiến trúc tổng thể và phân tầng

**Q1.1 [Mục đích]** Vì sao tách View / Service / Repository / Engine? Nếu dồn hết logic vào View thì mất gì?
<details><summary>Đáp án</summary>

- **Engine** test được mà không cần HTTP hay DB.
- **Dùng chung**: API, dashboard (`web_views.py`) và `TransactionService` cùng gọi một engine. Code cũ để `web_views` tự khởi tạo engine, dẫn tới logic bị lặp.
- **Repository** gom mọi truy vấn về một chỗ, nên việc lọc theo `user_id` được kiểm soát tập trung.
- **View** chỉ lo HTTP: đọc query, phân quyền, trả JSON.
- Dồn hết vào View thì mất cả 4 lợi ích trên, và không chứng minh được tiêu chí "engine độc lập với HTTP".
</details>

**Q1.2 [Thực thi]** Kể đường đi của `GET /api/v1/analytics/burn-rate/?lookback_days=30` từ lúc vào tới lúc trả JSON.
<details><summary>Đáp án</summary>

1. [urls.py:130-134](../apps/finance/urls.py#L130-L134) → `BurnRateForecastAPIView.get` ([analytics_views.py:326-364](../apps/finance/views/analytics_views.py#L326-L364)).
2. Phân quyền `IsStudentOwner.has_permission`: chỉ cho phép user đã xác thực JWT.
3. `BurnRateQuerySerializer` ([analytics_serializers.py:56-70](../apps/finance/serializers/analytics_serializers.py#L56-L70)) kiểm tra `lookback_days` trong 7–90 và `reference_date` (tùy chọn).
4. `AnalyticsService.forecast_burn_rate(user_id=request.user.id, ...)` ([analytics_service.py:118-166](../apps/finance/services/analytics_service.py#L118-L166)).
5. Repository lấy trong 4 câu SQL: tổng số dư ví (`get_total_balance`, [wallet_repo.py:39](../apps/finance/repositories/wallet_repo.py#L39)), danh mục cố định (`get_fixed_category_ids`, [budget_repo.py:92](../apps/finance/repositories/budget_repo.py#L92)), hóa đơn chờ (`get_pending_fixed_bills_total`, [budget_repo.py:106](../apps/finance/repositories/budget_repo.py#L106)) và lịch sử chi (`get_expense_history`, [transaction_repo.py:96](../apps/finance/repositories/transaction_repo.py#L96)).
6. `BurnRateForecaster(...).analyze(records)` ([burn_rate_engine.py:84](../apps/finance/engines/burn_rate_engine.py#L84)): validate → preprocess → `has_enough_data` → `compute` → `BurnRateResult` ([contracts.py:143](../apps/finance/engines/contracts.py#L143)).
7. `result.to_dict()` → `APIResponse.success(data=...)` ([responses.py:18-30](../core/responses.py#L18-L30)) → `{"success": true, "status": "success", "message": ..., "data": {...}}`.
</details>

**Q1.3 [Kỹ thuật]** Làm sao **chứng minh** (không chỉ hứa) rằng engine không phụ thuộc Django?
<details><summary>Đáp án</summary>

- Test `test_engines_do_not_import_django` ([test_engine_isolation.py:17](../tests/engines/test_engine_isolation.py#L17)) đọc mã nguồn mọi file `apps/finance/engines/*.py`, phân tích bằng `ast.parse`, duyệt `ast.walk` để tìm nút `Import`/`ImportFrom` có root module là `django` hoặc `rest_framework`.
- Thêm vào đó, toàn bộ thư mục `tests/engines/` chạy **không** có `@pytest.mark.django_db`.
- Ở Pha 1 đã gỡ bỏ `from django.conf import settings` khỏi `model_registry.py` (thay bằng constructor `artifact_dir`) nên test AST xanh 100%. File này bị xóa ở v2.0 và được khôi phục ở v2.1 (D3) khi Pha 6 có model RandomForest train trên Berka; test AST vẫn xanh.
</details>

**Q1.4 [Phản biện]** "Đồ án nhỏ mà chia nhiều tầng như vậy có phải over-engineering không?"
<details><summary>Đáp án</summary>

- Đúng là tốn thêm file. Nhưng mỗi tầng đều có lý do **kiểm chứng được**: test cô lập engine, lọc `user_id` ở đúng một chỗ, engine được dùng lại ở 3 nơi.
- Ngược lại, nhóm **chủ động không dùng** Factory, Observer hay registry tự đăng ký lớp con vì không có vấn đề nào cần chúng (plan §2.3). Đây chính là tiêu chí "không dùng pattern cho có".
</details>

**Q1.5 [Biên]** Engine ném `InvalidEngineInputError` thì người dùng nhận được gì?
<details><summary>Đáp án</summary>

Engine định nghĩa `InvalidEngineInputError(ValueError)` thuần Python tại [exceptions.py:11](../apps/finance/engines/exceptions.py#L11) (chứa `self.errors`). Ở tầng Service (`AnalyticsService`, [analytics_service.py:163](../apps/finance/services/analytics_service.py#L163), [:195](../apps/finance/services/analytics_service.py#L195), [:245](../apps/finance/services/analytics_service.py#L245), [:334](../apps/finance/services/analytics_service.py#L334), [:368](../apps/finance/services/analytics_service.py#L368)), lỗi này được bắt và dịch thành `DomainValidationException` → `custom_exception_handler` ([exceptions.py:146-156](../core/exceptions.py#L146-L156)) → HTTP **400** (`test_service_translates_invalid_input_to_domain_validation` ở [test_analytics_service.py:141](../tests/test_analytics_service.py#L141)):

```json
{"success": false, "status": "error", "error_code": "validation_error", "message": "...", "error": {"code": "validation_error", "message": "...", "details": ...}}
```

Engine không biết HTTP; việc dịch lỗi là trách nhiệm của Service.
</details>

### 2.2. `BaseFinancialAnalyzer` và contract dữ liệu

**Q2.1 [Kỹ thuật]** Gọi `BaseFinancialAnalyzer(reference_date=date(2026,11,1))` thì chuyện gì xảy ra? Vì sao?
<details><summary>Đáp án</summary>

Ném `TypeError: Can't instantiate abstract class BaseFinancialAnalyzer ...` (kiểm chứng tại [test_base_analyzer.py:84](../tests/engines/test_base_analyzer.py#L84)). Lớp kế thừa `ABC` ([base_analyzer.py:25](../apps/finance/engines/base_analyzer.py#L25)) và có 4 phương thức `@abstractmethod` chưa được cài đặt (`preprocess`, `has_enough_data`, `insufficient_result`, `compute`), nên Python chặn ngay lúc tạo đối tượng.
</details>

**Q2.2 [Thực thi]** Lớp con quên cài `compute`. Lỗi xuất hiện lúc nào: lúc định nghĩa class, lúc import, hay lúc tạo đối tượng?
<details><summary>Đáp án</summary>

**Lúc tạo đối tượng.** Định nghĩa class và import vẫn chạy bình thường, chỉ đến khi gọi `IncompleteAnalyzer(reference_date=...)` mới ném `TypeError` (nhắc `compute` ở [base_analyzer.py:117-120](../apps/finance/engines/base_analyzer.py#L117-L120)). Được kiểm chứng bởi `test_subclass_missing_compute_raises_type_error` ([test_base_analyzer.py:90](../tests/engines/test_base_analyzer.py#L90)).
</details>

**Q2.3 [Mục đích]** Template Method trong `analyze()` là gì? Vì sao lớp con không nên override `analyze()`?
<details><summary>Đáp án</summary>

- `analyze()` ([base_analyzer.py:87-99](../apps/finance/engines/base_analyzer.py#L87-L99)) cố định thứ tự `validate_transactions → preprocess → has_enough_data → insufficient_result / compute`. Lớp con chỉ điền các hook cụ thể.
- Nhờ vậy không engine nào "quên" validate hay quên kiểm tra thiếu dữ liệu (sửa lỗi G6: 1 giao dịch đã dự báo ngày cạn ví). Hàm cũng giữ lại `validation_warnings` trên `df.attrs` nếu `preprocess()` tạo DataFrame mới.
- Python không cưỡng chế `final` lúc chạy (`typing.final` là cảnh báo cho type checker). Việc bảo vệ dựa vào quy ước `@final` cộng với test thứ tự hook `test_analyze_calls_hooks_in_order` ([test_base_analyzer.py:110](../tests/engines/test_base_analyzer.py#L110)).
</details>

**Q2.4 [Kỹ thuật]** `Generic[TResult]` với `TypeVar("TResult", bound=AnalysisResult)` giúp gì? Lúc chạy Python có kiểm tra không?
<details><summary>Đáp án</summary>

- Khai báo tại [base_analyzer.py:22-25](../apps/finance/engines/base_analyzer.py#L22-L25) với `AnalysisResult` ([contracts.py:125](../apps/finance/engines/contracts.py#L125)). Giúp IDE và mypy biết mỗi engine con (như `BurnRateForecaster(BaseFinancialAnalyzer[BurnRateResult])`) trả về đúng kiểu kết quả cụ thể. `bound=AnalysisResult` bảo đảm mọi kết quả đều có `status`, `meta`, `to_dict()`.
- **Lúc chạy Python không kiểm tra kiểu trả về** — đây là type hint phục vụ đọc hiểu, IDE và static check.
</details>

**Q2.5 [Kỹ thuật]** `@dataclass(frozen=True, slots=True)` nghĩa là gì? Gán `result.status = AnalysisStatus.OK` thì sao? Có "lỗ hổng" nào không?
<details><summary>Đáp án</summary>

- `frozen=True` ([contracts.py:93](../apps/finance/engines/contracts.py#L93), [contracts.py:125](../apps/finance/engines/contracts.py#L125)): gán lại trường có sẵn như `result.status = ...` ném `dataclasses.FrozenInstanceError`, ngăn View sửa nhầm kết quả và cho phép so sánh `==` trong test.
- `slots=True` (Python 3.10+): đối tượng không có `__dict__` (`hasattr(result, "__dict__") == False`), tiết kiệm RAM và không gắn thêm thuộc tính tự do.
- **Lỗ hổng & cách khóa**: `frozen` chỉ "nông" — nếu `params` là `dict` thường thì vẫn sửa phần tử bên trong được. `EngineMeta.__post_init__` ([contracts.py:114-117](../apps/finance/engines/contracts.py#L114-L117)) bọc `params` vào `types.MappingProxyType` nên gán `result.meta.params[...] = ...` ném `TypeError` (kiểm chứng tại [test_base_analyzer.py:144](../tests/engines/test_base_analyzer.py#L144)).
</details>

**Q2.6 [Kỹ thuật]** Vì sao `class AnalysisStatus(str, Enum)` mà không chỉ `Enum`?
<details><summary>Đáp án</summary>

- Định nghĩa tại [contracts.py:20-38](../apps/finance/engines/contracts.py#L20-L38): giá trị vừa là `Enum` vừa là `str`, nên `AnalysisStatus.OK == "OK"` là `True` và chuyển sang JSON giữ được chuỗi `"OK"`.
- Frontend nhận được 1 trong 4 chuỗi ổn định (`OK`, `INSUFFICIENT_DATA`, `ZERO_BURN`, `NON_POSITIVE_BALANCE`), tránh gõ nhầm chuỗi ma thuật.
</details>

**Q2.7 [Thiết kế]** Engine mới **stateless** (cấu hình ở constructor, dữ liệu truyền vào `analyze`). Engine cũ **stateful** (`_raw_data`, `_is_preprocessed`, `_last_report`). Cách mới lợi gì?
<details><summary>Đáp án</summary>

- `BaseFinancialAnalyzer` ([base_analyzer.py:57-70](../apps/finance/engines/base_analyzer.py#L57-L70)) chỉ giữ cấu hình read-only `_reference_date` và `_tz`; dữ liệu truyền qua `analyze(records)` ([test_base_analyzer.py:124-128](../tests/engines/test_base_analyzer.py#L124-L128) chứng minh 1 instance dùng lại được cho 2 tập dữ liệu khác nhau).
- Loại bỏ lỗi gọi sai thứ tự `_is_preprocessed`, an toàn đa luồng, dễ test và khớp chữ ký `analyze(...)` trên Class Diagram.
- Lớp `LegacyAnalyzer` và các alias cũ (`BurnRateAnalyzer`, `BurnRatePredictor`, `AnomalyDetectionEngine`, `AnomalyDetector`) đã được xóa hoàn toàn ở Pha 4 (quyết định D4).
</details>

**Q2.8 [Biên]** Danh sách rỗng `[]` và dữ liệu sai kiểu bị xử lý khác nhau. Vì sao?
<details><summary>Đáp án</summary>

- **Rỗng** (`[]` hoặc `pd.DataFrame()` rỗng, [validation.py:100-105](../apps/finance/engines/validation.py#L100-L105)): hợp lệ (người dùng mới chưa có giao dịch) -> trả DataFrame rỗng đúng cột, đi qua `has_enough_data()` -> `INSUFFICIENT_DATA` (kiểm chứng ở [test_base_analyzer.py:131](../tests/engines/test_base_analyzer.py#L131)).
- **Sai kiểu / sai schema** ([validation.py:108-116](../apps/finance/engines/validation.py#L108-L116)): ném `InvalidEngineInputError` -> Service dịch sang HTTP 400 ở Pha 4. Tách biệt hai trường hợp tránh che giấu bug dữ liệu.
</details>

**Q2.9 [Dự đoán]** `records = [{"id": "1", "amount": "abc", "transaction_date": "2026-11-01"}, {"id": "1", "amount": -5, "transaction_date": "2026-11-02"}]`. Kết quả là gì?
<details><summary>Đáp án</summary>

`validate_transactions()` ([validation.py:123-290](../apps/finance/engines/validation.py#L123-L290)) duyệt hết toàn bộ dòng và ném `InvalidEngineInputError` ([exceptions.py:11-44](../apps/finance/engines/exceptions.py#L11-L44)) với `errors` chứa đủ cả 3 lỗi:
- `(row=0, field="amount")`: `'abc'` không ép được sang số;
- `(row=1, field="amount")`: `-5.0 <= 0`;
- `(row=1, field="id")`: `id '1'` bị trùng với dòng 0.

Hành vi này được khóa bởi `test_collects_all_errors_across_rows` ([test_validation.py:149](../tests/engines/test_validation.py#L149)).
</details>

**Q2.10 [Phản biện]** "Sao không dùng Pydantic cho contract?"
<details><summary>Đáp án</summary>

- Dùng Pydantic phải thêm gói vào `requirements.txt` (vi phạm Luật cứng #6).
- Output contract dùng `@dataclass(frozen=True, slots=True)` + `_serialize_contract_value` trong [contracts.py:55-139](../apps/finance/engines/contracts.py#L55-L139) hoàn toàn bằng stdlib.
- Đầu vào giao dịch dạng bảng được kiểm tra trực tiếp trong [validation.py:69](../apps/finance/engines/validation.py#L69) rồi trả về `pd.DataFrame` sẵn cho Pandas/NumPy.
</details>

### 2.3. Validation và tiền xử lý dữ liệu

**Q3.1 [Dự đoán]** Giao dịch có `transaction_date = 2026-11-04T23:30:00Z`. Sau tiền xử lý, nó thuộc ngày nào?
<details><summary>Đáp án</summary>

**2026-11-05**, vì đó là 06:30 sáng giờ Việt Nam (UTC+7). Trong `validate_transactions()` ([validation.py:278-283](../apps/finance/engines/validation.py#L278-L283)), datetime aware được gọi `.tz_convert(tz)` (mặc định `VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")`), được kiểm chứng bởi `test_naive_datetime_assumed_local_with_warning` ([test_validation.py:165](../tests/engines/test_validation.py#L165)). Code cũ chia ngày theo UTC nên xếp nhầm sang 04/11 (lỗi F4).
</details>

**Q3.2 [Thực thi]** Giải thích chuỗi `tz_convert → normalize → resample("D").sum() → reindex(..., fill_value=0)`: mỗi bước biến dữ liệu thành gì?
<details><summary>Đáp án</summary>

Cài đặt tại `to_local_daily_series()` ([preprocessing.py:21](../apps/finance/engines/preprocessing.py#L21)):
1. `tz_convert("Asia/Ho_Chi_Minh")` ([preprocessing.py:72-76](../apps/finance/engines/preprocessing.py#L72-L76)): đổi mốc giờ sang giờ VN, thời điểm tuyệt đối giữ nguyên.
2. `normalize()` ([preprocessing.py:78](../apps/finance/engines/preprocessing.py#L78)): cắt về 00:00 của ngày đó.
3. `resample("D").sum()` ([preprocessing.py:79-83](../apps/finance/engines/preprocessing.py#L79-L83)): gộp thành mỗi ngày một dòng = tổng chi trong ngày. Chỉ có các ngày nằm giữa giao dịch đầu và giao dịch cuối.
4. `reindex(pd.date_range(start, reference_date), fill_value=0)` ([preprocessing.py:88](../apps/finance/engines/preprocessing.py#L88)): thêm đủ mọi ngày trong cửa sổ, kể cả các ngày **sau** giao dịch cuối, với giá trị `0.0`.
</details>

**Q3.3 [Biên]** Sinh viên chi đều từ ngày 1 đến ngày 15, ngày 16–30 không chi, `reference_date` là ngày 30. Nếu không `reindex` thì burn rate sai thế nào?
<details><summary>Đáp án</summary>

`resample` dừng ở ngày 15, nên trung bình chỉ tính trên 15 ngày thay vì 30 ngày. Burn rate bị **gấp đôi** (`60.000đ` thay vì `30.000đ`) và ngày cạn ví đến sớm giả tạo (lỗi G5, CS02). Đã có test `test_trailing_idle_days_reduce_burn` ([test_burn_rate.py:91](../tests/engines/test_burn_rate.py#L91)) bảo vệ.
</details>

**Q3.4 [Kỹ thuật]** Vì sao Repository trả `Decimal` còn engine lại dùng `float`? Có rủi ro không?
<details><summary>Đáp án</summary>

- `Decimal` chính xác tuyệt đối cho cộng trừ tiền và lưu DB. Pandas, NumPy, scikit-learn làm việc với `float64` -> ở biên vào `validate_transactions()` ép sang `float64` ([validation.py:206-236](../apps/finance/engines/validation.py#L206-L236), [validation.py:294](../apps/finance/engines/validation.py#L294)).
- Ở đầu ra JSON qua `to_dict()` ([contracts.py:72-73](../apps/finance/engines/contracts.py#L72-L73)), mọi `Decimal` được làm tròn tới đồng nguyên bằng `ROUND_HALF_UP` -> `int` (VNĐ không có xu).
- **Cấm** dùng float để cộng/trừ số dư ví ở Service/Repository.
</details>

**Q3.5 [Dự đoán]** `Decimal("0.1") + Decimal("0.2")` và `0.1 + 0.2` cho ra gì?
<details><summary>Đáp án</summary>

`Decimal('0.3')` và `0.30000000000000004`. Đây là lý do tiền phải dùng `Decimal` ở tầng nghiệp vụ.
</details>

**Q3.6 [Mục đích]** Vì sao phải tách khoản cố định (`is_fixed`) khỏi chi tiêu biến đổi?
<details><summary>Đáp án</summary>

- Tiền phòng KTX 450.000đ đóng vào ngày 3 làm burn rate của tuần đầu tháng trông như hơn 100.000đ/ngày, dẫn tới báo động sai.
- Cách làm: `split_fixed_variable()` ([preprocessing.py:100](../apps/finance/engines/preprocessing.py#L100)) tách chi cố định sang `fixed_costs_in_window`, burn rate chỉ đo chi **biến đổi**; còn hóa đơn chờ đến hạn (`get_pending_fixed_bills_total`, [budget_repo.py:106](../apps/finance/repositories/budget_repo.py#L106)) được **trừ thẳng** vào `available_balance` bằng `Decimal` ([burn_rate_engine.py:197](../apps/finance/engines/burn_rate_engine.py#L197)).
- Kiểm chứng qua `test_fixed_ktx_bill_excluded` và `test_pending_bill_reduces_available_balance` ([test_burn_rate.py:108-151](../tests/engines/test_burn_rate.py#L108-L151)).
</details>

**Q3.7 [Thiết kế]** `is_fixed` được xác định thế nào? Cách đó có hạn chế gì?
<details><summary>Đáp án</summary>

- Một giao dịch là cố định nếu cột `is_fixed == True` hoặc `category_id` nằm trong `fixed_category_ids` lấy từ `RecurringBill` đang hoạt động (`is_active=True, is_deleted=False`, [budget_repo.py:92](../apps/finance/repositories/budget_repo.py#L92)).
- Hạn chế:
  1. Mua món khác trong cùng danh mục gắn với `RecurringBill` cũng bị tách là cố định (vd SV `24520001` có vé xe buýt gắn danh mục `Di chuyển & Xe buýt` nên mọi khoản chi trong danh mục đó được tách cố định).
  2. Sinh viên không khai báo `RecurringBill` thì tiền phòng bị tính vào chi biến đổi.
- Cả hai hạn chế đã được ghi trong `docs/analytics_engine_explained.md` §3.7.
</details>

### 2.4. Burn-Rate Forecaster

**Q4.1 [Dự đoán]** 30 ngày, mỗi ngày chi 50.000đ; số dư 1.000.000đ; `reference_date` = 10/11/2026; không có hóa đơn chờ; `safety_buffer` = 0. Tính `daily_burn_rate`, ngày cạn, `recommended_daily_limit`, `is_burn_rate_critical`.
<details><summary>Đáp án</summary>

Kiểm chứng trực tiếp tại `test_constant_spend_exact_forecast` ([test_burn_rate.py:46](../tests/engines/test_burn_rate.py#L46)):
- `daily_burn_rate` = **50.000** (`huber_daily_trend`).
- 1.000.000 // 50.000 = 20 ngày → cạn ví ngày **2026-11-30**.
- Từ 10/11 đến 30/11 là **21 ngày** (`_remaining_days_in_month`, [burn_rate_engine.py:199](../apps/finance/engines/burn_rate_engine.py#L199)) → hạn mức = `round(1.000.000 / 21)` = **47.619đ/ngày**.
- `is_burn_rate_critical` = **False**, vì điều kiện là `predicted_exhaustion_date < month_end_date` ([burn_rate_engine.py:517](../apps/finance/engines/burn_rate_engine.py#L517)) mà ở đây cạn đúng ngày cuối 30/11.
</details>

**Q4.2 [Dự đoán]** Như Q4.1, nhưng ngày thứ 16 chi thêm 1.500.000đ. Mean, linear trend và Huber trend (cả hai fit trên chuỗi ngày) cho ra bao nhiêu?
<details><summary>Đáp án</summary>

Số đã kiểm chứng qua `test_single_spike_huber_robust` ([test_burn_rate.py:153](../tests/engines/test_burn_rate.py#L153)):
- `mean_baseline` = **100.000**;
- `linear_daily_trend` = **104.839**;
- `huber_daily_trend` = **50.000**.

Huber giảm trọng số của ngày đột biến nên giữ được mức chi "điển hình". Khoản 1,5 triệu đó do Anomaly Detector cảnh báo riêng.
</details>

**Q4.3 [Mục đích]** Vì sao fit Huber trên chuỗi chi **theo ngày** mà không fit trên chuỗi **lũy kế**?
<details><summary>Đáp án</summary>

- Một ngày chi đột biến trên chuỗi ngày trở thành một **bậc thang** trên chuỗi lũy kế: mọi điểm sau đó đều bị dịch lên, nên Huber không còn nhận ra đó là ngoại lai.
- Đã giải thích ngay trong docstring `BurnRateForecaster.compute()` ([burn_rate_engine.py:426-455](../apps/finance/engines/burn_rate_engine.py#L426-L455)) cùng số kiểm chứng: Huber trên lũy kế cho slope **121.995**, linear trên lũy kế cho **125.083**, trong khi chuỗi theo ngày trả về **50.000**.
</details>

**Q4.4 [Kỹ thuật]** Huber loss khác bình phương sai số (OLS) ở đâu? Tham số `epsilon` làm gì?
<details><summary>Đáp án</summary>

- Sai số nhỏ (`|r| ≤ ε·σ`) bị phạt theo **bình phương**, giống OLS (`LinearRegression` trong `_estimate_methods`, [burn_rate_engine.py:406](../apps/finance/engines/burn_rate_engine.py#L406)).
- Sai số lớn bị phạt **tuyến tính**, nên một điểm ngoại lai kéo đường hồi quy ít hơn nhiều (`HuberRegressor`, [burn_rate_engine.py:411](../apps/finance/engines/burn_rate_engine.py#L411)).
- scikit-learn mặc định `epsilon = 1.35`: đạt khoảng 95% hiệu quả của OLS khi dữ liệu phân phối chuẩn nhưng vẫn kháng nhiễu.
</details>

**Q4.5 [Phản biện]** "Nhóm từng nói 'load-only, không fit trong luồng serving'. Sao giờ lại fit mỗi khi có request?"
<details><summary>Đáp án</summary>

- Nguyên tắc load-only áp dụng cho **mô hình học từ dữ liệu của cả cohort**: train tốn thời gian và cần tập huấn luyện.
- Ở đây `HuberRegressor` fit trên chuỗi chi **≤ 30–90 ngày của chính người dùng** ([burn_rate_engine.py:409-424](../apps/finance/engines/burn_rate_engine.py#L409-L424)): mất vài mili giây, kết quả xác định.
- Artifact cũ `burn_rate_huber.joblib` thực chất là trọng số cố định `[0.45, 0.55]` (F1), không học từ dữ liệu nào. Ngoài ra backtest trên 6 SV seed ([evaluate_burn_rate.py:116](../scripts/evaluate_burn_rate.py#L116)) cho thấy `huber_daily_trend` thắng MAE ở **4/6 SV** (Mean MAE `282.184đ` vs `mean_baseline` `291.895đ`).
</details>

**Q4.6 [Biên]** Với mỗi tình huống sau, cho biết `status`, ngày cạn và hạn mức/ngày: (a) chỉ 1 giao dịch; (b) số dư khả dụng ≤ 0; (c) không có chi biến đổi nào trong cửa sổ; (d) ngày cạn tính ra sau hơn 365 ngày. Số dư khả dụng có âm được không?
<details><summary>Đáp án</summary>

Cài đặt tại `has_enough_data()` / `insufficient_result()` / `compute()` ([burn_rate_engine.py:314-518](../apps/finance/engines/burn_rate_engine.py#L314-L518)) và khóa bởi `test_edge_statuses` ([test_burn_rate.py:173-298](../tests/engines/test_burn_rate.py#L173-L298)):
- (a) `INSUFFICIENT_DATA`; ngày cạn = `None`; hạn mức = số dư khả dụng chia số ngày còn lại.
- (b) `NON_POSITIVE_BALANCE`; ngày cạn = `reference_date`; hạn mức = `0`.
- (c) `ZERO_BURN`; ngày cạn = `None`; hạn mức = số dư khả dụng chia số ngày còn lại.
- (d) `OK` kèm warning `beyond_horizon`; ngày cạn = `None` (khi `days_until_exhaustion > 365`).
- Số dư **ví** không thể âm nhờ `CheckConstraint`. Nhưng **số dư khả dụng** `current_balance - pending_fixed_bills` thì **có thể âm**, khi hóa đơn chờ lớn hơn số dư (`test_edge_statuses[negative_available_balance]`).
</details>

**Q4.7 [Mục đích]** Vì sao khi `INSUFFICIENT_DATA` vẫn trả hạn mức/ngày nhưng không trả ngày cạn?
<details><summary>Đáp án</summary>

- Hạn mức (`_recommended_daily_limit`, [burn_rate_engine.py:207](../apps/finance/engines/burn_rate_engine.py#L207)) chỉ cần số dư khả dụng và số ngày còn lại trong tháng: hai con số chắc chắn, không cần đoán hành vi.
- Ngày cạn cần burn rate đáng tin, mà 1–2 giao dịch thì `has_enough_data` chặn lại để không dự báo bừa.
</details>

**Q4.8 [Dự đoán]** Chi xen kẽ: một ngày 50.000đ, một ngày 0đ, trong 30 ngày. Mean và Huber cho ra bao nhiêu? Vì sao khác nhau?
<details><summary>Đáp án</summary>

Kiểm chứng tại `test_zero_days_are_filled` ([test_burn_rate.py:72](../tests/engines/test_burn_rate.py#L72)):
- `mean_baseline` = **25.000đ**; `huber_daily_trend` = **22.583đ** (khi chuỗi bắt đầu ở 50.000đ).
- Cả hai mức 50.000 và 0 đều cách xa đường trung tâm nên Huber hạ trọng số cả hai phía; ngoài ra backtest 6 SV trên seed ([evaluate_burn_rate.py](../scripts/evaluate_burn_rate.py)) vẫn cho kết quả Huber có MAE trung bình tốt nhất nên giữ làm mặc định và ghi nhận rõ đây là **hạn chế đã biết**.
</details>

**Q4.9 [Kỹ thuật]** `ewm(span=7, adjust=False)` dùng hệ số α bằng bao nhiêu? Viết công thức cập nhật.
<details><summary>Đáp án</summary>

α = 2 / (span + 1) = **0,25** (với `EWM_SPAN_DAYS = 7` tại [burn_rate_engine.py:33](../apps/finance/engines/burn_rate_engine.py#L33), tính tại [burn_rate_engine.py:397](../apps/finance/engines/burn_rate_engine.py#L397)). Công thức: `s_t = 0,25·x_t + 0,75·s_{t−1}`. Ngày càng gần `reference_date` thì trọng số càng lớn.
</details>

**Q4.10 [Thiết kế]** Backtest chia 23 ngày để ước lượng và 7 ngày để kiểm tra. Nó đo cái gì? Vì sao không đo trên chính dữ liệu đã dùng để ước lượng? MAPE có điểm yếu gì?
<details><summary>Đáp án</summary>

Cài đặt trong `evaluate_backtest()` ([evaluate_burn_rate.py:116](../scripts/evaluate_burn_rate.py#L116)):
- Backtest đo **khả năng dự báo trên tương lai chưa thấy** (walk-forward 23/7). Đo trên chính dữ liệu train sẽ lạc quan giả (in-sample).
- MAE = trung bình `|dự báo − thực tế|`, tính bằng đồng trên đủ 7 ngày test.
- MAPE chia cho giá trị thực nên **bùng nổ hoặc chia cho 0** khi gặp ngày chi `0đ` (script phải lọc `nonzero_mask` khi tính MAPE và giữ MAE làm thước đo chính).
</details>

**Q4.11 [Biên]** Vì sao `days_until_exhaustion` dùng `floor` mà không dùng `round`?
<details><summary>Đáp án</summary>

Thực hiện bằng phép chia nguyên `int(self._available_balance // daily_burn_dec)` ([burn_rate_engine.py:508](../apps/finance/engines/burn_rate_engine.py#L508)): thận trọng để không "hứa" thêm một ngày mà tiền thực ra không đủ tiêu cho trọn ngày đó.
</details>

### 2.5. Spending Anomaly Detector

**Q5.1 [Dự đoán]** Một nhóm có các khoản (nghìn đồng) `[37, 38, 39, 40, 40, 41, 42, 43, 950]`. Tính median, MAD, M của khoản 950k, Q1, Q3, rào IQR. Khoản đó có bị gắn cờ không?
<details><summary>Đáp án</summary>

Kiểm chứng trực tiếp tại `test_single_outlier_flagged_with_reason` ([test_anomaly_detector.py:52](../tests/engines/test_anomaly_detector.py#L52)):
- median = **40.000**; MAD = **2.000**.
- M = 0,6745 × 910.000 / 2.000 ≈ **306,90**.
- Q1 = **39.000**; Q3 = **42.000**; rào IQR = 42.000 + 1,5 × 3.000 = **46.500**.
- **Có cờ**: M ≥ 3,5; số tiền > 46.500; số tiền ≥ 100.000.
</details>

**Q5.2 [Dự đoán]** Cũng nhóm đó, z-score cổ điển (`np.std`, `ddof=0`) của khoản 950k bằng bao nhiêu? Điều gì đáng chú ý?
<details><summary>Đáp án</summary>

z = **2,83**, đúng bằng √8 = √(n−1): giới hạn trên tuyệt đối khi n = 9. Khoản đó lớn gấp hơn 23 lần trung vị, nhưng z cổ điển **không thể** vượt 2,83. Nếu ngưỡng đặt là 3 thì khoản này lọt.
</details>

**Q5.3 [Logic]** Vì sao |z| ≤ √(n−1) khi dùng `ddof=0`? Hãy chứng minh cho trường hợp xấu nhất.
<details><summary>Đáp án</summary>

Xét n−1 giá trị bằng a và một giá trị bằng a + d.
- Trung bình = a + d/n.
- Độ lệch của điểm khác biệt = d(n−1)/n.
- Phương sai = d²(n−1)/n², nên độ lệch chuẩn = d√(n−1)/n.
- z = [d(n−1)/n] / [d√(n−1)/n] = **√(n−1)**.

Đây là giá trị cực đại (Shiffler, 1988). Ý nghĩa: điểm ngoại lai kéo **cả** trung bình **lẫn** độ lệch chuẩn về phía nó. Hệ quả: n = 3 cho tối đa 1,41; n = 7 cho 2,45; ngưỡng 2,5 vô dụng khi n ≤ 7 (lỗi G8 của code cũ; được khóa bằng `test_small_sample_never_flags` tại [test_anomaly_detector.py:123](../tests/engines/test_anomaly_detector.py#L123)).
</details>

**Q5.4 [Mục đích]** Masking (che lấp) là gì? Cho ví dụ có số liệu.
<details><summary>Đáp án</summary>

- Masking là khi nhiều khoản bất thường cùng kéo trung bình và độ lệch chuẩn lên, khiến chúng "che" cho nhau.
- Kiểm chứng qua `test_masking_three_outliers_still_flagged` ([test_anomaly_detector.py:69](../tests/engines/test_anomaly_detector.py#L69)): 14 khoản 35.000–48.000đ cộng 900k, 950k, 1.000k:
  - z cổ điển chỉ đạt `2,01 / 2,16 / 2,30`, nên **lọt hết** ở ngưỡng 2,5;
  - robust M đạt `144,5 / 152,9 / 161,4`, rào IQR = `59.000`, nên **bắt được cả 3** ([anomaly_engine.py:341-347](../apps/finance/engines/anomaly_engine.py#L341-L347)).
</details>

**Q5.5 [Kỹ thuật]** Hằng số 0,6745 và ngưỡng 3,5 lấy từ đâu?
<details><summary>Đáp án</summary>

- `MODIFIED_Z_SCALE = 0.6745` ([anomaly_engine.py:34](../apps/finance/engines/anomaly_engine.py#L34)) là phân vị 75% của phân phối chuẩn tắc (`MAD ≈ 0,6745·σ`), đưa M về cùng thang với z-score.
- `DEFAULT_Z_THRESHOLD = 3.5` ([anomaly_engine.py:35](../apps/finance/engines/anomaly_engine.py#L35)) là ngưỡng do Iglewicz & Hoaglin (1993) khuyến nghị và xuất hiện trong `meta.params`.
</details>

**Q5.6 [Thiết kế]** Vì sao cần **cả** robust z **và** IQR **và** `min_amount`? Đánh đổi là gì?
<details><summary>Đáp án</summary>

- Cài đặt tại `SpendingAnomalyDetector.compute()` ([anomaly_engine.py:341-347](../apps/finance/engines/anomaly_engine.py#L341-L347)): hai phép kiểm định độc lập cùng đồng ý giúp ít báo động giả hơn.
- `DEFAULT_MIN_ANOMALY_AMOUNT = 100.000` ([anomaly_engine.py:37](../apps/finance/engines/anomaly_engine.py#L37), `test_below_min_amount_not_flagged` ở [test_anomaly_detector.py:170](../tests/engines/test_anomaly_detector.py#L170)) loại bỏ khoản nhỏ dù có lệch (vd 60k giữa 10k).
- Đánh đổi: precision tăng (đạt `0.9000` trên seed) nhưng recall có thể giảm nếu khoản bất thường thấp hơn 100k.
</details>

**Q5.7 [Biên]** MAD = 0 khi nào? Luật dự phòng là gì? Vì sao không dùng meanAD để thay?
<details><summary>Đáp án</summary>

- MAD = 0 khi **hơn nửa nhóm có cùng một số tiền**, ví dụ cơm 40.000đ mỗi ngày.
- Luật dự phòng cài đặt tại [anomaly_engine.py:349-356](../apps/finance/engines/anomaly_engine.py#L349-L356): `x > Q3 + 1,5·IQR` **và** `x ≥ 3 × median` **và** `x ≥ min_amount`, kèm warning `mad_zero_fallback`.
- Không dùng meanAD vì ngoại lai kéo meanAD lên khiến M chỉ đạt 2,88–3,21 (< 3,5, bỏ sót).
</details>

**Q5.8 [Dự đoán]** Nhóm gồm 15 khoản 40.000đ và 1 khoản 200.000đ. Có gắn cờ không? Đi qua nhánh code nào?
<details><summary>Đáp án</summary>

Kiểm chứng tại `test_mad_zero_fallback` ([test_anomaly_detector.py:135](../tests/engines/test_anomaly_detector.py#L135)):
- `MAD = 0` nên đi vào nhánh `flag_mad_zero` ([anomaly_engine.py:349-356](../apps/finance/engines/anomaly_engine.py#L349-L356)).
- Rào IQR = `40.000`; `200.000 > 40.000`, `200.000 >= 3 × 40.000 = 120.000`, `200.000 >= 100.000`.
- Kết quả: **có cờ** (`robust_z = None`), kèm warning `mad_zero_fallback`.
</details>

**Q5.9 [Mục đích]** Vì sao so sánh trong **cùng danh mục**? Lấy số liệu từ seed làm ví dụ.
<details><summary>Đáp án</summary>

Với SV `24520001` chạy thật qua `SpendingAnomalyDetector`, trung vị từng nhóm: `Ăn uống Làng Đại học` **39.000đ**, `Học phí & Giáo trình` **78.500đ**, `Mua sắm & Phụ kiện Công nghệ` **96.500đ** (chi tiết ở `test_cross_category_no_false_positive`, [test_anomaly_detector.py:91](../tests/engines/test_anomaly_detector.py#L91)). So toàn cục sẽ báo động giả mọi giao dịch mua sách/phụ kiện.
</details>

**Q5.10 [Biên]** (a) Danh mục có 5 mẫu, user có tổng 25 giao dịch: so với nhóm nào? (b) Danh mục có 5 mẫu, user có tổng 12 giao dịch thì sao?
<details><summary>Đáp án</summary>

Theo phân cấp ở `_annotate_group_stats()` ([anomaly_engine.py:215-249](../apps/finance/engines/anomaly_engine.py#L215-L249)):
- (a) So với toàn bộ giao dịch biến đổi của user, `comparison_group = "user_all"` (kiểm chứng ở [test_anomaly_detector.py:121](../tests/engines/test_anomaly_detector.py#L121)).
- (b) `has_enough_data()` trả `False` ([anomaly_engine.py:251](../apps/finance/engines/anomaly_engine.py#L251)) → `INSUFFICIENT_DATA`, **không gắn cờ** ([test_anomaly_detector.py:123](../tests/engines/test_anomaly_detector.py#L123)).
</details>

**Q5.11 [Phản biện]** "Sao không dùng IsolationForest cho nghe 'AI' hơn?"
<details><summary>Đáp án</summary>

- Artifact `anomaly_iforest.joblib` cũ chỉ có 1 đặc trưng `amount` và gắn cờ cả `5.000đ` (F2). Với 1 chiều, IF không hơn IQR mà khó giải thích.
- Đã gỡ IF 1 chiều khỏi luồng mặc định ở [anomaly_engine.py](../apps/finance/engines/anomaly_engine.py); nếu dùng ở Pha 6 cần đa đặc trưng + đánh giá precision/recall minh bạch.
</details>

**Q5.12 [Thực thi]** Gọi `POST /analytics/anomalies/scan/` hai lần liên tiếp. Bảng `BudgetAlertLog` thay đổi thế nào ở lần thứ hai?
<details><summary>Đáp án</summary>

**Không thay đổi** (kiểm chứng bởi `test_scan_idempotent`, [test_analytics_engine.py:69-116](../tests/test_analytics_engine.py#L69-L116)). View `AnomalyScanAPIView.post` ([analytics_views.py:408-449](../apps/finance/views/analytics_views.py#L408-L449)) gọi `AnalyticsService.scan_anomalies()` ([analytics_service.py:200-278](../apps/finance/services/analytics_service.py#L200-L278)): lần 2 `new_ids` = các ID bị gắn cờ trừ đi `already_flagged_ids`, cộng thêm kiểm tra `create_anomaly_alert_if_absent()` ([budget_repo.py:130](../apps/finance/repositories/budget_repo.py#L130)) nên tổng alert không tăng.
</details>

**Q5.13 [Kỹ thuật]** `df.groupby("category_id")["amount"].transform("median")` khác `.agg("median")` thế nào? Vì sao ở đây dùng `transform`?
<details><summary>Đáp án</summary>

- Trong `_annotate_group_stats()` ([anomaly_engine.py:222-227](../apps/finance/engines/anomaly_engine.py#L222-L227)): `transform` trả về Series **cùng index với DataFrame gốc** để so sánh vector hóa từng dòng với trung vị/MAD của chính nhóm nó mà không phải merge lại.
- Ngược lại `.agg(...)` dùng lúc xuất bảng tóm tắt `groups` ([anomaly_engine.py:372](../apps/finance/engines/anomaly_engine.py#L372)) khi chỉ cần mỗi danh mục một dòng.
</details>

**Q5.14 [Biên]** Ở đường real-time (`evaluate_candidate`), vì sao lịch sử **không chứa** chính giao dịch đang xét?
<details><summary>Đáp án</summary>

`TransactionService.record_transaction()` ([transaction_service.py:81-106](../apps/finance/services/transaction_service.py#L81-L106)) gọi `detector.evaluate_candidate(history, candidate)` **trước khi** gọi `transaction_repo.create(...)`, đồng thời bên trong `evaluate_candidate()` ([anomaly_engine.py:495-496](../apps/finance/engines/anomaly_engine.py#L495-L496)) còn lọc bỏ `candidate["id"]` khỏi `history` để chống rò rỉ dữ liệu nếu caller vô tình truyền kèm.
</details>

**Q5.15 [Thiết kế]** Precision/recall đo trên 18 nhãn `INTENTIONAL_ANOMALY` nghĩa là gì? Hạn chế của phép đo này?
<details><summary>Đáp án</summary>

- Kết quả chạy thật từ `scripts/evaluate_anomaly_seed.py` ([evaluate_anomaly_seed.py:55](../scripts/evaluate_anomaly_seed.py#L55)): `TP = 18`, `FP = 2`, `FN = 0` → `Precision = 18/20 = 0.9000`, `Recall = 18/18 = 1.0000`, `F1 = 0.9474`.
- Hạn chế: nhãn do nhóm sinh trong dữ liệu tổng hợp; ở Pha 6 có thể đối chiếu thêm trên tập IBM Credit Card Transactions để kiểm tra tổng quát hóa.
</details>

### 2.6. Financial Health Score và Strategy

**Q6.1 [Dự đoán]** Ngân sách 4.500.000đ; hôm nay là ngày 15 của tháng 30 ngày; đã chi 2.700.000đ; `days_until_exhaustion` = 10; còn 16 ngày trong tháng; tỷ lệ chi không thiết yếu 40%; tỷ lệ anomaly 5%; thu từ đầu tháng 4.500.000đ. Tính 5 điểm thành phần, tổng điểm và nhãn.
<details><summary>Đáp án</summary>

Kiểm chứng trực tiếp tại `test_health_score_components_and_weights` ([test_health_score.py:48](../tests/engines/test_health_score.py#L48)):
| Thành phần | Cách tính | Điểm |
| :-- | :-- | :-: |
| `budget_pace` | pace = 2,7tr / (4,5tr × 15/30) = 1,2 → 100 × (2 − 1,2) / (2 − 1) | **80** |
| `runway` | min(10/16, 1) × 100 | **62,5** |
| `essential_mix` | 100 × (70 − 40) / (70 − 30) | **75** |
| `anomaly_rate` | 100 × (1 − 0,05/0,10) | **50** |
| `cashflow` | (4,5 − 2,7) / 4,5 = 0,4 → kẹp còn 0,2 → (0,2 + 1) / 1,2 × 100 | **100** |

Tổng = 0,3·80 + 0,3·62,5 + 0,2·75 + 0,1·50 + 0,1·100 = **72,75 → 73** → **WARNING** (dải 50–74, chiến lược `EMERGENCY_SURVIVAL`).
</details>

**Q6.2 [Logic]** Vì sao `budget_pace` dùng **tiến độ** mà không dùng "đã chi / ngân sách"?
<details><summary>Đáp án</summary>

- Cài đặt tại [health_score.py:232-246](../apps/finance/engines/health_score.py#L232-L246): `expected_to_date = budget_f * (self.reference_date.day / self._days_in_month)`, so sánh `spent_mtd` theo tỷ lệ ngày đã qua trong tháng.
- Chỉ giữ giao dịch của đúng `(reference_date.year, reference_date.month)` trong `preprocess()` ([health_score.py:194-200](../apps/finance/engines/health_score.py#L194-L200), test `test_health_score_uses_current_month_only` ở [test_health_score.py:101](../tests/engines/test_health_score.py#L101)) để sửa lỗi G3 cộng dồn 60 ngày.
</details>

**Q6.3 [Biên]** Sinh viên chưa đặt ngân sách tháng. Điểm được tính thế nào?
<details><summary>Đáp án</summary>

- `BudgetRepository.get_month_budget_limit()` ([budget_repo.py:119](../apps/finance/repositories/budget_repo.py#L119)) trả `None` → `_collect_raw_components` bỏ qua `budget_pace` và thêm warning `missing_monthly_budget` ([health_score.py:259-260](../apps/finance/engines/health_score.py#L259-L260)).
- Trong `compute()` ([health_score.py:422-436](../apps/finance/engines/health_score.py#L422-L436)), mỗi thành phần còn lại được chia cho `total_base_weight` (`norm_weight = item["base_weight"] / total_base_weight`) để tổng trọng số luôn bằng `1.0` (kiểm chứng ở [test_health_score.py:89-98](../tests/engines/test_health_score.py#L89-L98)).
</details>

**Q6.4 [Phản biện]** "Trọng số 30/30/20/10/10 ở đâu ra? Có chủ quan không?"
<details><summary>Đáp án</summary>

- Thừa nhận đây là **trọng số chuyên gia** (hằng số `WEIGHT_*` ở [health_score.py:36-40](../apps/finance/engines/health_score.py#L36-L40), công khai trong `meta.params`), ưu tiên 60% tổng điểm cho nguy cơ vượt tiến độ và cạn tiền.
- Bù lại: minh bạch qua mảng `components` breakdown, tính tay lại được 100%, không giả vờ là học máy.
</details>

**Q6.5 [Kỹ thuật]** Strategy Pattern ở `SavingStrategy`: tính đa hình nằm ở đâu? Muốn thêm một chiến lược mới thì phải sửa những gì?
<details><summary>Đáp án</summary>

- `FinancialHealthScorer.compute()` ([health_score.py:456-464](../apps/finance/engines/health_score.py#L456-L464)) gọi `strategy.build_recommendation(...)` trên kiểu trừu tượng `SavingStrategy` ([risk_classifier.py:16](../apps/finance/engines/risk_classifier.py#L16)); tùy theo `risk_level` sẽ chạy `BalancedEarlyMonthStrategy` ([risk_classifier.py:34](../apps/finance/engines/risk_classifier.py#L34)) hoặc `EmergencyEndOfMonthStrategy` ([risk_classifier.py:53](../apps/finance/engines/risk_classifier.py#L53)).
- Thêm chiến lược mới chỉ cần thêm lớp con kế thừa `SavingStrategy` và chỉnh nhánh chọn trong `FinancialHealthScorer`.
</details>

**Q6.6 [Phản biện]** "Có 2 chiến lược thì if/else là đủ, Strategy Pattern có thừa không?"
<details><summary>Đáp án</summary>

Trả lời thẳng thắn:
- Nếu chỉ trả text tĩnh thì if/else đủ dùng. Giữ Strategy vì mỗi chiến lược có công thức trần chi tiêu riêng (`1.0x` vs `EMERGENCY_CAP_FACTOR = 0.75` tại [risk_classifier.py:56](../apps/finance/engines/risk_classifier.py#L56)) cùng bộ `action_items` riêng, và khớp Class Diagram của đồ án.
</details>

**Q6.7 [Thực thi]** Health Score lấy `days_until_exhaustion` từ đâu? Code cũ làm việc này thế nào, có vấn đề gì?
<details><summary>Đáp án</summary>

- Code mới: `AnalyticsService.financial_health()` ([analytics_service.py:280-337](../apps/finance/services/analytics_service.py#L280-L337)) gọi `self.forecast_burn_rate(...)` trước rồi truyền `burn_result.days_until_exhaustion`, `burn_result.status` và `burn_result.recommended_daily_limit` vào `FinancialHealthScorer`.
- Code cũ (`RiskClassifier`, đã xóa ở Pha 3): tự khởi tạo `BurnRateAnalyzer` bên trong nó (engine lồng engine), khiến hai engine dính chặt khó test riêng lẻ.
</details>

### 2.7. Model Registry (Singleton) và dữ liệu thật

> *(Phạm vi v2.1 — 05/12/2026: Pha 6 **đã chạy** trên dữ liệu thật Berka; RandomForest thắng rõ LogisticRegression và luật 1 ngưỡng nên theo D3 **giữ lại** `MLModelRegistry` để nạp `artifacts/risk_rf_berka.joblib`. Số liệu: [ml_risk_berka_model_card.md](ml_risk_berka_model_card.md).)*

**Q7.1 [Mục đích]** Singleton `MLModelRegistry` giải quyết vấn đề gì? Khi nào **không** nên dùng?
<details><summary>Đáp án</summary>

- `joblib.load` tốn công đọc đĩa và unpickle. Nếu có mô hình chỉ đọc, không đổi, thì chia sẻ một bản qua RAM cache giữa các request là an toàn và tiết kiệm — đó là lý do ban đầu nhóm có `MLModelRegistry`.
- **Không** nên giữ Singleton khi không còn artifact thật nào cần nạp (quyết định D3), hoặc khi đối tượng có trạng thái thay đổi theo từng request.
- **Hiện trạng v2.1:** 3 engine thống kê vẫn tính trực tiếp trên dữ liệu sinh viên (không nạp file). Chỉ `MLRiskClassifier` cần model RandomForest ~0,8 MB đã train trên Berka → registry nạp đúng 1 lần/process và dùng chung cho mọi request. Ở v2.0 (chưa có Pha 6) registry từng bị xóa; nó chỉ quay lại khi có artifact thật kèm script train + manifest.
</details>

**Q7.2 [Kỹ thuật]** Double-checked locking với `threading.Lock` trong `__new__` dùng để làm gì? `functools.cache` thay được không? Singleton có phải "duy nhất toàn hệ thống" không?
<details><summary>Đáp án</summary>

- Khóa lớp trong `MLModelRegistry.get_instance()` và `_cache_lock` trong `ModelRegistry.get_model()` ngăn hai luồng cùng lúc khởi tạo 2 đối tượng hoặc load cùng file `.joblib` hai lần ([model_registry.py](../apps/finance/engines/model_registry.py)).
- `ModelRegistry(artifact_dir=...)` nhận đường dẫn qua constructor (không import Django). `functools.cache` trên một hàm helper cũng làm được việc cache, nhưng lớp có `reset_instance()` giúp test thay registry dễ hơn.
- Singleton chỉ duy nhất **trong một process**. Chạy nhiều worker (ví dụ gunicorn với 4 worker) thì có 4 bản riêng.
</details>

**Q7.3 [Biên]** Thiếu file artifact thì chuyện gì xảy ra? Hệ thống nên phản ứng thế nào?
<details><summary>Đáp án</summary>

- `ModelRegistry.get_model()` ném `FileNotFoundError` kèm đường dẫn thiếu.
- `AnalyticsService.ml_risk()` bắt lỗi này và đổi thành `ModelUnavailableException` → HTTP `503 model_unavailable`; các API khác (Health Score, Burn-rate…) vẫn chạy bình thường. Có test `test_missing_artifact_returns_503`.
</details>

**Q7.4 [Mục đích]** Vì sao nói Berka là dữ liệu **thật**, còn Student Spending Habits thì không?
<details><summary>Đáp án</summary>

- Mô tả trên Kaggle của Student Spending Habits ghi *"all data is entirely fictional"*. Daily Transactions ghi *"dummy transactions"*.
- Berka (PKDD'99) là dữ liệu thật của một ngân hàng Séc, đã ẩn danh, được công bố cho cuộc thi khám phá tri thức.
</details>

**Q7.5 [Logic]** Rò rỉ thời gian (temporal leakage) trong Berka là gì?
<details><summary>Đáp án</summary>

- Nếu dùng cả giao dịch **sau** ngày vay để dự đoán khoản vay có trả được không, thì chỉ một luật `min(balance) ≥ 0` đã tách tốt/xấu gần như hoàn hảo, vì người nợ đọng thì số dư âm.
- Mô hình như vậy "biết trước tương lai" và vô dụng khi dùng thật.
- Đúng là phải chỉ dùng giao dịch **trước** ngày vay.
</details>

**Q7.6 [Phản biện]** "Mô hình học từ người vay ở Séc thập niên 1990 thì áp cho sinh viên Việt Nam được không?"
<details><summary>Đáp án</summary>

- Không áp trực tiếp được: đây là **lệch miền dữ liệu** (domain shift).
- Cách giảm thiểu: chỉ dùng đặc trưng dạng **tỷ lệ**, không phụ thuộc đơn vị tiền tệ (chi/thu, số dư nhỏ nhất / thu nhập, hệ số biến thiên). Kết quả hiển thị là "tham khảo".
- Quyết định chính vẫn dựa vào Health Score minh bạch.
- Nói rõ hạn chế này thì thuyết phục hơn là giấu đi.
</details>

**Q7.7 [Kỹ thuật]** Dữ liệu có khoảng 606 khoản tốt và 76 khoản xấu. Vì sao dùng `StratifiedKFold` và PR-AUC thay vì accuracy?
<details><summary>Đáp án</summary>

- Lớp xấu chỉ chiếm khoảng 11%. Một mô hình đoán tất cả là "tốt" đã đạt accuracy **88,9%** (606/682) mà không có giá trị gì.
- `StratifiedKFold` giữ nguyên tỷ lệ tốt/xấu trong mọi fold.
- PR-AUC tập trung vào khả năng bắt lớp thiểu số, là lớp cần quan tâm.
</details>

**Q7.8 [Mục đích]** Chronos-Bolt dùng để làm gì? Vì sao không đưa vào app?
<details><summary>Đáp án</summary>

- Chronos-Bolt là mô hình dự báo chuỗi thời gian pre-trained, dùng được zero-shot. Ở đây nó chỉ làm **mốc so sánh** trong backtest offline.
- Không đưa vào app vì phải kéo theo PyTorch (vài trăm MB) chỉ để dự báo một chuỗi khoảng 30 điểm.
</details>

### 2.8. Service, Repository, View, API và bảo mật

**Q8.1 [Biên]** Gọi `GET /analytics/anomalies/?user_id=<id của B>` khi đang đăng nhập bằng A. Chuyện gì xảy ra?
<details><summary>Đáp án</summary>

- `DateRangeQuerySerializer` ([analytics_serializers.py:14-49](../apps/finance/serializers/analytics_serializers.py#L14-L49)) và mọi query serializer của Module 5 không khai báo trường `user_id`, nên tham số này bị **bỏ qua**.
- Cả 6 View ([analytics_views.py:354-568](../apps/finance/views/analytics_views.py#L354-L568)) luôn truyền `user_id=request.user.id` lấy từ JWT token, tức A chỉ thấy dữ liệu của A.
- Kiểm chứng trực tiếp tại `test_other_user_data_never_leaks` ([test_analytics_api.py:129-215](../tests/test_analytics_api.py#L129-L215)) trên đủ 6 endpoint + CSV export.
</details>

**Q8.2 [Kỹ thuật]** Vì sao `user_id` trong Repository là tham số **keyword-only** (đứng sau dấu `*`) và không có giá trị mặc định?
<details><summary>Đáp án</summary>

- Keyword-only (`*, user_id: UUID | str`) ở [wallet_repo.py:39](../apps/finance/repositories/wallet_repo.py#L39), [transaction_repo.py:64](../apps/finance/repositories/transaction_repo.py#L64), [:96](../apps/finance/repositories/transaction_repo.py#L96), [:169](../apps/finance/repositories/transaction_repo.py#L169), [:193](../apps/finance/repositories/transaction_repo.py#L193), [budget_repo.py:92](../apps/finance/repositories/budget_repo.py#L92), [:106](../apps/finance/repositories/budget_repo.py#L106), [:119](../apps/finance/repositories/budget_repo.py#L119), [:130](../apps/finance/repositories/budget_repo.py#L130) buộc người gọi viết rõ `user_id=...`, nên không thể đảo nhầm vị trí tham số.
- Không có giá trị mặc định nên quên truyền `user_id=` sẽ ném `TypeError` ngay lập tức (kiểm chứng tại `test_repository_user_id_is_keyword_only`, [test_analytics_service.py:26-35](../tests/test_analytics_service.py#L26-L35)), không bao giờ lấy nhầm dữ liệu toàn hệ thống.
</details>

**Q8.3 [Thực thi]** Trong `scan_anomalies` có `@transaction.atomic`. Nếu việc tạo alert thứ 3 bị lỗi thì 2 alert đầu và các cờ `is_anomaly` đã cập nhật sẽ ra sao?
<details><summary>Đáp án</summary>

**Rollback toàn bộ** ([analytics_service.py:200-278](../apps/finance/services/analytics_service.py#L200-L278)): không còn alert nào được tạo và không cờ nào được lưu trong DB (cả `bulk_update_anomaly_flags` lẫn các `create_anomaly_alert_if_absent` đều bị hoàn tác). Dữ liệu không bao giờ dừng ở trạng thái làm dở một nửa.
</details>

**Q8.4 [Kỹ thuật]** `bulk_update` khác vòng lặp `save()` thế nào? Có bẫy gì với `BaseModel`?
<details><summary>Đáp án</summary>

- `TransactionRepository.bulk_update_anomaly_flags()` ([transaction_repo.py:193-217](../apps/finance/repositories/transaction_repo.py#L193-L217)) cập nhật hàng loạt trong 1 lệnh SQL thay vì N lệnh `save()`.
- Vì `bulk_update` **không gọi `save()`** nên bỏ qua `auto_now` của trường `updated_at`; do đó phải gán tay `tx.updated_at = timezone.now()` và đưa `"updated_at"` vào danh sách cột cập nhật ([transaction_repo.py:211-215](../apps/finance/repositories/transaction_repo.py#L211-L215)).
</details>

**Q8.5 [Kỹ thuật]** N+1 query là gì? `django_assert_max_num_queries` kiểm tra điều gì?
<details><summary>Đáp án</summary>

- N+1: lấy N bản ghi bằng 1 truy vấn, rồi mỗi bản ghi lại truy vấn thêm 1 lần để lấy dữ liệu liên quan (ví dụ tên danh mục), tổng cộng N+1 truy vấn.
- `select_related` hoặc `.values("category__name")` trong [transaction_repo.py:121-148](../apps/finance/repositories/transaction_repo.py#L121-L148) giải quyết bằng JOIN.
- Fixture `django_assert_max_num_queries(5)` kiểm chứng tại `test_query_count_bounded` ([test_analytics_api.py:241-251](../tests/test_analytics_api.py#L241-L251)): toàn bộ `GET /api/v1/analytics/burn-rate/` kèm JWT auth chạy `<= 5` câu SQL (1 auth + 4 repo).
</details>

**Q8.6 [Mục đích]** Test `test_api_matches_service_output` để làm gì?
<details><summary>Đáp án</summary>

Kiểm chứng tại [test_analytics_api.py:31-72](../tests/test_analytics_api.py#L31-L72) cho 4 API trả JSON (`burn-rate`, `anomalies`, `financial-health`, `spending-structure`): bảo đảm tầng View không tính toán hay biến đổi số liệu trên đường từ `AnalyticsService` ra HTTP JSON.
</details>

**Q8.7 [Biên]** Các request sau trả về gì: `start_date > end_date`; khoảng thời gian 2 năm; `lookback_days=0`; `export_format=pdf`?
<details><summary>Đáp án</summary>

Tất cả đều bị query serializer ([analytics_serializers.py:14-102](../apps/finance/serializers/analytics_serializers.py#L14-L102)) chặn và trả HTTP **400** với `error_code = "validation_error"`, phần `error.details` chỉ rõ trường sai (kiểm chứng tại `test_invalid_query_returns_400`, [test_analytics_api.py:111-127](../tests/test_analytics_api.py#L111-L127)).
</details>

**Q8.8 [Kỹ thuật]** Hàm `envelope(serializer)` dùng để làm gì trên Swagger?
<details><summary>Đáp án</summary>

Cài đặt tại [analytics_serializers.py:272-289](../apps/finance/serializers/analytics_serializers.py#L272-L289) cùng `ErrorEnvelopeSerializer` ([analytics_serializers.py:259-266](../apps/finance/serializers/analytics_serializers.py#L259-L266)): bọc mỗi Data Serializer vào đúng cấu trúc `{"success", "status", "message", "data": {...}}` khớp `APIResponse.success()` ([responses.py:18-30](../core/responses.py#L18-L30)). Kiểm chứng `/api/schema/` không warning bởi `test_schema_generates_without_warnings` ([test_analytics_api.py:306-332](../tests/test_analytics_api.py#L306-L332)) và `manage.py spectacular --validate --fail-on-warn`.
</details>

**Q8.9 [Phản biện]** "`IsStudentOwner.has_object_permission` có được gọi ở các API analytics không?"
<details><summary>Đáp án</summary>

- **Không.** `has_object_permission` chỉ chạy khi view gọi `check_object_permissions` (ví dụ qua `get_object()` của `GenericAPIView`). Các `APIView` analytics ([analytics_views.py:326-568](../apps/finance/views/analytics_views.py#L326-L568)) không lấy một đối tượng đơn lẻ nào và cũng không chứa `Model.objects`.
- Lớp bảo vệ thật sự là `request.user.id` từ JWT + Repository lọc bắt buộc theo `user_id` keyword-only.
</details>

### 2.9. Xuất báo cáo

**Q9.1 [Biên]** Ghi chú là `=HYPERLINK("http://x","Bấm")`. File CSV xuất ra ghi gì vào ô đó? Vì sao?
<details><summary>Đáp án</summary>

Hàm `sanitize_spreadsheet_cell()` ([exporters.py:26-45](../apps/finance/engines/exporters.py#L26-L45)) nhận diện ký tự đầu thuộc `FORMULA_INJECTION_PREFIXES = ("=", "+", "-", "@", "\t", "\r")` ([exporters.py:23](../apps/finance/engines/exporters.py#L23)) và biến ô thành `'=HYPERLINK("http://x","Bấm")`. Dấu `'` ở đầu buộc Excel hiểu là chuỗi văn bản thuần túy, không thực thi công thức (kiểm chứng tại [test_exporters.py:19-36](../tests/engines/test_exporters.py#L19-L36) và `test_export_filename_and_injection` [test_analytics_api.py:253-304](../tests/test_analytics_api.py#L253-L304)).
</details>

**Q9.2 [Kỹ thuật]** Vì sao CSV được mã hóa `utf-8-sig` (có BOM)?
<details><summary>Đáp án</summary>

Cài đặt tại `CSVReportExporter.generate()` ([exporters.py:136](../apps/finance/engines/exporters.py#L136)): Excel trên Windows dựa vào UTF-8 BOM (`b"\xef\xbb\xbf"`) để nhận diện đúng bảng mã UTF-8, tránh lỗi font tiếng Việt (kiểm chứng tại [test_exporters.py:61](../tests/engines/test_exporters.py#L61)).
</details>

**Q9.3 [Kỹ thuật]** Header `filename=` và `filename*=UTF-8''...` khác nhau thế nào?
<details><summary>Đáp án</summary>

`AnalyticsService.build_export()` ([analytics_service.py:605-614](../apps/finance/services/analytics_service.py#L605-L614)) sinh đồng thời `filename="bao-cao-chi-tieu_<code >_<start>_<end>.<ext>"` (ASCII an toàn cho trình duyệt cũ) và `filename*=UTF-8''...` (RFC 5987 đã `quote` tên có dấu tiếng Việt cho trình duyệt hiện đại), được kiểm chứng tại [test_analytics_api.py:285-299](../tests/test_analytics_api.py#L285-L299).
</details>

**Q9.4 [Thiết kế]** Muốn thêm xuất PDF thì phải làm gì?
<details><summary>Đáp án</summary>

Tạo lớp `PDFReportExporter` kế thừa `BaseReportExporter` ([exporters.py:68-87](../apps/finance/engines/exporters.py#L68-L87)) và override `generate()`, thêm nhánh chọn trong `AnalyticsService.build_export()` ([analytics_service.py:597-601](../apps/finance/services/analytics_service.py#L597-L601)) và thêm `"pdf"` vào `ExportReportQuerySerializer.export_format` ([analytics_serializers.py:96-101](../apps/finance/serializers/analytics_serializers.py#L96-L101)). Không phải sửa `CSVReportExporter` hay `ExcelReportExporter` (Strategy Pattern, nguyên lý Open/Closed).
</details>

### 2.10. Kiểm thử và tái lập

**Q10.1 [Mục đích]** Vì sao test engine không cần DB?
<details><summary>Đáp án</summary>

Chạy nhanh (~2.5 giây cho toàn bộ `tests/engines/` gồm **65 case** không gắn `@pytest.mark.django_db`), cô lập được lỗi logic/validation, và bản thân việc chạy không cần DB kết hợp test AST ([test_engine_isolation.py:17](../tests/engines/test_engine_isolation.py#L17)) là bằng chứng engine độc lập với Django.
</details>

**Q10.2 [Kỹ thuật]** `@pytest.mark.parametrize` giúp gì? Cho ví dụ trong module này.
<details><summary>Đáp án</summary>

Một hàm test chạy với nhiều bộ input, và mỗi bộ được báo cáo riêng:
- `test_invalid_rows_raise` ([test_validation.py:132](../tests/engines/test_validation.py#L132)): 11 case input lỗi ở Pha 1.
- `test_edge_statuses` ([test_burn_rate.py:173-264](../tests/engines/test_burn_rate.py#L173-L264)): 6 kịch bản biên của `BurnRateForecaster` (1 giao dịch, số dư 0, số dư khả dụng âm, chỉ có chi cố định, vượt 365 ngày, Huber fallback).
</details>

**Q10.3 [Mục đích]** "Tái lập" trong dự án này nghĩa là gì cụ thể? Cần những điều kiện nào?
<details><summary>Đáp án</summary>

- Cùng seed (`--seed 221` trong `seed_data` và [evaluate_burn_rate.py](../scripts/evaluate_burn_rate.py)), cùng `reference_date`, cùng `meta.version` thì output giống hệt 100% (`test_deterministic`, [test_burn_rate.py:331](../tests/engines/test_burn_rate.py#L331)).
- Điều kiện: engine không gọi `date.today()` (truyền `reference_date` qua constructor); Repository sắp xếp cố định (`order_by("transaction_date", "id")`, [transaction_repo.py:135](../apps/finance/repositories/transaction_repo.py#L135)); mọi chỗ ngẫu nhiên đều cố định seed.
</details>

**Q10.4 [Biên]** `test_stability_shuffle_and_append_normal` kiểm tra tính chất gì?
<details><summary>Đáp án</summary>

Kiểm chứng tại [test_anomaly_detector.py:179](../tests/engines/test_anomaly_detector.py#L179):
- Kết quả **không phụ thuộc thứ tự** dữ liệu đầu vào (đảo `reversed(base)` vẫn ra cùng danh sách `id` bất thường nhờ sort theo `(_local_iso, id)`).
- **Ổn định** với nhiễu nhỏ: thêm một khoản bình thường `40.000đ` thì tập giao dịch bị gắn cờ không đổi, và `evaluate_candidate` tự lọc bỏ chính nó nếu vô tình nằm trong `history`.
</details>

**Q10.5 [Phản biện]** "Test do chính nhóm viết, trên dữ liệu chính nhóm tạo, thì chứng minh được gì?"
<details><summary>Đáp án</summary>

- Test chứng minh code **làm đúng đặc tả**, đối chiếu với ví dụ tính tay độc lập.
- Test **không** chứng minh độ chính xác ngoài đời thật. Đó là việc của backtest và đánh giá trên dữ liệu thật (Berka, IBM ở Pha 6).
- Tách bạch hai loại bằng chứng này là câu trả lời đúng.
</details>

**Q10.6 [Logic]** Plan ban đầu từng sai 2 chỗ (giới hạn z-score theo `ddof`, và Huber trên chuỗi lũy kế). Phát hiện ra nhờ đâu? Bài học là gì?
<details><summary>Đáp án</summary>

- Phát hiện nhờ **chạy code tính số thật** trước khi viết đáp án cho test:
  - z thực tế 2,83 với n = 9, không khớp công thức (n−1)/√n = 2,67;
  - Huber trên lũy kế ra 121.995 thay vì khoảng 50.000.
- Bài học: không tin một công thức hay nhận định (kể cả do AI viết) khi chưa chạy kiểm chứng.
</details>

### 2.11. Câu hỏi vấn đáp khó (giảng viên phản biện)

**Q11.1** "Bỏ RF/MLP rồi thì đồ án còn gì là 'phân tích dự báo'?"
<details><summary>Đáp án</summary>

- Vẫn còn dự báo burn rate bằng hồi quy kháng nhiễu, được chọn bằng backtest có số liệu.
- Phát hiện bất thường bằng thống kê kháng nhiễu, có đo precision/recall.
- Nếu làm Pha 6: thêm RandomForest train trên dữ liệu ngân hàng thật, có cross-validation.
- Dự báo nằm ở **phương pháp có đánh giá**, không nằm ở tên mô hình.
</details>

**Q11.2** "Burn rate của em có dự báo được Tết hay đợt đóng học phí đầu kỳ không?"
<details><summary>Đáp án</summary>

- **Không.** Mô hình không học được tính mùa vụ từ 30 ngày dữ liệu. Đây là giới hạn đã ghi.
- Khoản lớn biết trước thì nên khai báo là `RecurringBill` hoặc hóa đơn chờ, để được trừ thẳng vào số dư khả dụng.
</details>

**Q11.3** "Ngưỡng 3,5 có hợp với sinh viên không? Em lấy đâu ra?"
<details><summary>Đáp án</summary>

- Đây là ngưỡng chuẩn trong tài liệu (Iglewicz & Hoaglin).
- Nhóm kiểm tra nó bằng precision/recall trên seed (và IBM nếu làm Pha 6), và có test cho thấy tác động khi đổi ngưỡng.
- Ngưỡng là một hằng có tên và được ghi vào `meta.params`, nên đổi được mà vẫn minh bạch.
</details>

**Q11.4** "Engine thì stateless, mà Registry lại là Singleton giữ trạng thái. Có mâu thuẫn không?"
<details><summary>Đáp án</summary>

Không mâu thuẫn. Registry chỉ giữ **mô hình chỉ đọc** (`risk_rf_berka.joblib`), giống như hằng số được nạp một lần. `MLRiskClassifier` vẫn được tạo mới mỗi request và không giữ dữ liệu của bất kỳ người dùng nào giữa các request.
</details>

**Q11.5** "Hai request cùng lúc gọi scan anomalies thì sao?"
<details><summary>Đáp án</summary>

- Trả lời thật: cả hai có thể cùng thấy một tập `new_ids` và tạo alert trùng (race condition).
- Có thể giảm bằng cách kiểm tra alert đã tồn tại bên trong transaction cùng `select_for_update` trên các giao dịch liên quan.
- Chặn tuyệt đối thì cần một `UniqueConstraint` có điều kiện, tức phải thêm migration, và việc đó cần nhóm duyệt.
- Nêu đúng giới hạn và hướng xử lý.
</details>

**Q11.6** "Sao không dùng ARIMA hay Prophet?"
<details><summary>Đáp án</summary>

- Chuỗi chỉ khoảng 30 điểm và có nhiều ngày 0đ. ARIMA cần chuỗi dài và dừng; Prophet kéo theo thư viện nặng.
- Nhóm so sánh các phương pháp đơn giản bằng backtest. Nếu có thời gian thì dùng Chronos-Bolt làm mốc so sánh offline.
</details>

**Q11.7** "Chuyển `Decimal` sang `float` có làm mất tiền không?"
<details><summary>Đáp án</summary>

- Không. Engine chỉ **đọc** để tính thống kê và **không ghi** tiền vào DB.
- Mọi phép cộng trừ số dư đều diễn ra ở Service bằng `Decimal`, bên trong `@transaction.atomic` có `select_for_update`.
</details>

**Q11.8** "Nếu bây giờ em phải giải thích hàm `compute()` của burn rate trong 2 phút, em nói gì?"
<details><summary>Đáp án</summary>

Dùng khung Block Model:
1. **Mục đích**: ước lượng mức chi điển hình mỗi ngày để dự báo ngày cạn ví.
2. **Thực thi**: lấy chuỗi ngày đã điền đủ ngày 0 → tính 4 phương pháp → chọn Huber nếu có ≥ 14 ngày → chia số dư khả dụng cho burn rate → gán `status` theo bảng các trường hợp biên.
3. **Ví dụ** Q4.1: kết quả 30/11/2026.
4. **Giới hạn**: không bắt được tính mùa vụ, và ước lượng thấp với kiểu chi xen kẽ.
</details>

---

## 3. Bài tập PRIMM thực hành (làm sau khi code xong pha tương ứng)

| # | Pha | Predict (ghi đáp án ra giấy trước) | Run | Investigate | Modify | Make |
| :-: | :-: | :-- | :-- | :-- | :-- | :-- |
| E1 | 2 | Output Q4.1 | Gọi `BurnRateForecaster(...).analyze(records)` trong `python -X utf8` hoặc qua test | In chuỗi ngày sau `reindex`; đếm số ngày 0 | Đổi `lookback_days` 30 → 14: kết quả nào đổi, vì sao? | Viết test cho trường hợp "chi tăng dần 10%/tuần" |
| E2 | 2 | Output Q4.2 cho cả 4 phương pháp | Chạy `scripts/evaluate_burn_rate.py` | Xem SV nào có MAE cao nhất, mở dữ liệu xem vì sao | Thay Huber bằng median trượt 7 ngày: MAE đổi thế nào? | Thêm phương pháp mới vào backtest |
| E3 | 3 | Output Q5.1 và Q5.8 | Chạy detector trên đúng 2 nhóm đó | In bảng `groups` (median, MAD, rào) | Đổi `z_threshold` 3,5 → 2,5: test nào đỏ? | Viết test cho nhóm có 2 mức giá (cơm 35k/45k) |
| E4 | 3 | Output Q6.1 | Gọi `FinancialHealthScorer` với dữ liệu Q6.1 | In breakdown từng thành phần | Bỏ ngân sách tháng: tổng điểm mới là bao nhiêu? | Thêm thành phần "số ngày không chi" và lý giải trọng số |
| E5 | 4 | Response khi gọi `?user_id=<B>` | Swagger hoặc Postman với 2 tài khoản seed | Xem log số truy vấn SQL | Xóa `user_id=` khỏi một lời gọi repo: chuyện gì xảy ra? (Đáp: `TypeError` vì là keyword-only bắt buộc) | Viết test cho endpoint export với khoảng ngày rỗng |
| E6 | 6 | Accuracy nếu đoán tất cả là "tốt" trên Berka | Chạy `train_risk_berka.py` | So sánh F1 của luật đơn giản, LogisticRegression, RF | Cố ý dùng cả giao dịch sau ngày vay: điểm tăng vọt → giải thích | Thêm 1 đặc trưng mới và đánh giá lại |

---

## 4. Checklist tự đánh giá cho từng thành viên

| Phần | Giải thích 2 phút không nhìn code | Đúng ≥ 1 câu mỗi loại (Thực thi / Mục đích / Biên / Dự đoán / Phản biện) | Làm xong bài PRIMM | Ký xác nhận |
| :-- | :-: | :-: | :-: | :-: |
| 2.1 Kiến trúc | ☐ | ☐ | — | |
| 2.2 Base & contract | ☐ | ☐ | — | |
| 2.3 Tiền xử lý | ☐ | ☐ | E1 ☐ | |
| 2.4 Burn-rate | ☐ | ☐ | E1 ☐ E2 ☐ | |
| 2.5 Anomaly | ☐ | ☐ | E3 ☐ | |
| 2.6 Health score | ☐ | ☐ | E4 ☐ | |
| 2.7 Registry & dữ liệu thật | ☐ | ☐ | E6 ☐ | |
| 2.8 API & bảo mật | ☐ | ☐ | E5 ☐ | |
| 2.9 Export | ☐ | ☐ | — | |
| 2.10 Test & tái lập | ☐ | ☐ | — | |

Gợi ý luyện tập: mỗi buổi, cặp đôi dùng prompt **P4** (giảng viên vấn đáp) trên một phần, đổi vai người hỏi và người trả lời.

---

## Nguồn tham khảo

- Schulte, C. (2008). *Block Model: an educational model of program comprehension as a tool for a scholarly approach to teaching*. ICER. Tóm tắt: [Raspberry Pi Foundation – Block Model](https://static.raspberrypi.org/files/curriculum/quickreads/12-Pedagogy_Summary_Block_Model_V3_2023.pdf), [K-State – The Block Model](https://textbooks.cs.ksu.edu/tlcs/4-designing-cs-lessons/06-the-block-model).
- Lehtinen, T. và cộng sự. *Automated Questions About Learners' Own Code Help to Detect Fragile Knowledge* — [arXiv:2306.16267](https://arxiv.org/pdf/2306.16267) (câu hỏi về thực thi khó hơn câu hỏi về text).
- Sentance, S., Waite, J., & Kallia, M. (2019). *Teaching computer programming with PRIMM: a sociocultural perspective*. Computer Science Education 29(2–3). Tóm tắt: [Raspberry Pi Foundation – PRIMM](https://static.raspberrypi.org/files/curriculum/quickreads/11-Pedagogy_Summary_PRIMM_V4_2023.pdf).
- Paul, R. & Elder, L. *The Thinker's Guide to the Art of Socratic Questioning* — [criticalthinking.org](https://www.criticalthinking.org/TGS_files/SocraticQuestioning2006.pdf).
- Anderson, L. W. & Krathwohl, D. R. (2001). *A Taxonomy for Learning, Teaching, and Assessing* (Bloom sửa đổi).
- Iglewicz, B. & Hoaglin, D. (1993). *How to Detect and Handle Outliers* (modified z-score, ngưỡng 3,5).
- Shiffler, R. E. (1988). *Maximum Z Scores and Outliers*. The American Statistician 42(1).
- Berka PKDD'99: [mô tả gốc](https://sorry.vse.cz/~berka/challenge/pkdd1999/berka.htm), [Kaggle mirror](https://www.kaggle.com/datasets/marceloventura/the-berka-dataset).
