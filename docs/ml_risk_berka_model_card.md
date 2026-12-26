# Model Card — Dự đoán Rủi ro Tài chính bằng RandomForest (Berka) — Pha 6

> Tài liệu mô tả mô hình học máy duy nhất của hệ thống: dữ liệu, đặc trưng, cách đánh giá, kết quả, giới hạn và cách huấn luyện lại. Mọi con số trong file này lấy từ [`artifacts/risk_rf_berka.manifest.json`](../artifacts/risk_rf_berka.manifest.json) do script huấn luyện tự ghi ra.

## 1. Tóm tắt 30 giây (dùng khi bảo vệ)

- **Bài toán**: Từ dòng tiền 60 ngày gần nhất của sinh viên, dự đoán xác suất rơi vào **khó khăn tài chính**.
- **Vì sao cần dữ liệu ngoài**: Dữ liệu seed của nhóm là dữ liệu tổng hợp, không có nhãn "ai thật sự gặp khó khăn". Huấn luyện trên nhãn tự đặt thì độ chính xác là vô nghĩa.
- **Dữ liệu thật có nhãn**: Berka PKDD'99 — giao dịch thật (đã ẩn danh) của một ngân hàng Séc 1993–1998; 682 khoản vay, trong đó **76 khoản vỡ nợ** (status B/D).
- **Mô hình**: `RandomForestClassifier` (400 cây, `min_samples_leaf=5`, `class_weight="balanced_subsample"`).
- **Kết quả kiểm chứng chéo** (5 fold × 10 lần): **ROC-AUC 0,807 ± 0,051**, thắng LogisticRegression (0,741), Gradient Boosting (0,757) và luật 1 ngưỡng (0,672).
- **Serving**: `GET /api/v1/analytics/ml-risk/`; model nạp **1 lần** qua Singleton `MLModelRegistry`.
- **Giới hạn**: Khác miền dữ liệu (người vay Séc ≠ sinh viên VN) → kết quả chỉ là **tín hiệu tham khảo**, đặt cạnh Điểm Sức khỏe Tài chính (công thức minh bạch), không thay thế nó.

## 2. Dữ liệu huấn luyện

| Hạng mục | Giá trị |
| :-- | :-- |
| Nguồn | [CTU Relational Learning Repository — Financial (Berka)](https://relational.fel.cvut.cz/dataset/Financial), truy cập công khai bằng tài khoản guest |
| Script tải | [`scripts/research/berka_export.py`](../scripts/research/berka_export.py) → `data/external/berka/` (không commit) |
| Mẫu | 682 khoản vay (1 khoản vay / tài khoản) |
| Nhãn | `1` = vỡ nợ (status **B** đã kết thúc chưa trả, **D** đang chạy nợ đọng) — 76 mẫu (11,1%); `0` = tốt (A, C) |
| Giao dịch dùng | 191.556 giao dịch của 682 tài khoản; **chỉ giao dịch TRƯỚC ngày vay** |
| Khoản cố định | `k_symbol` ∈ {`SIPO` hóa đơn gia đình, `UVER` trả nợ, `POJISTNE` bảo hiểm} ↔ hóa đơn định kỳ (`RecurringBill`) trong app |

**Chống rò rỉ thời gian (temporal leakage)**: repository gốc cảnh báo nếu dùng cả giao dịch sau ngày vay thì tách được tốt/xấu gần như hoàn hảo (người nợ đọng có số dư âm). Mô hình như vậy "biết trước tương lai" và vô dụng khi dùng thật. Nhóm chỉ lấy cửa sổ 60 ngày kết thúc **một ngày trước ngày vay**.

## 3. Đặc trưng (dùng chung cho huấn luyện và serving)

Cả script huấn luyện lẫn API đều gọi **cùng một hàm** [`compute_risk_features()`](../apps/finance/engines/risk_features.py) để tránh lệch train/serve. Mọi đặc trưng là **tỷ lệ** (chia cho thu nhập trung bình tháng `I`), nên không phụ thuộc đơn vị tiền (CZK hay VNĐ đều như nhau — có test `test_values_are_currency_independent`).

| Đặc trưng | Ý nghĩa | Trung vị nhóm tốt | Trung vị nhóm vỡ nợ | Độ quan trọng RF |
| :-- | :-- | --: | --: | --: |
| `min_balance_months` | Số dư thấp nhất / `I` | 1,026 | 0,490 | **0,195** |
| `weekly_expense_cv` | Độ biến động chi theo tuần | 1,378 | 1,556 | **0,176** |
| `mean_balance_months` | Số dư trung bình / `I` | 1,652 | 1,163 | 0,101 |
| `end_balance_months` | Số dư tại ngày tham chiếu / `I` | 1,700 | 1,239 | 0,099 |
| `balance_trend_months` | (Số dư cuối − đầu cửa sổ) / `I` | 0,046 | −0,035 | 0,092 |
| `fixed_expense_share` | Chi cố định / tổng chi | 0,121 | 0,000 | 0,091 |
| `low_balance_day_share` | Tỷ lệ ngày số dư < 0,5·`I` | 0,000 | 0,017 | 0,088 |
| `expense_to_income` | Tổng chi / tổng thu | 0,976 | 0,998 | 0,085 |
| `expense_growth` | Chi nửa sau / nửa đầu cửa sổ | 1,105 | 1,005 | 0,074 |

**Vì sao dùng biến động chi theo TUẦN, không theo NGÀY**: khách hàng Berka vài ngày mới có 1 giao dịch, sinh viên chi mỗi ngày. Bản theo ngày đạt ROC-AUC 0,812 nhưng phụ thuộc tần suất giao dịch (khác hẳn giữa 2 miền); bản theo tuần đạt 0,808 — gần như không mất gì mà an toàn hơn khi chuyển sang sinh viên.

**Dựng lại số dư**: app chỉ lưu số dư hiện tại của ví, nên số dư cuối mỗi ngày được dựng ngược: `số dư ngày d = số dư tại ngày tham chiếu − Σ dòng tiền ròng các ngày sau d`. Chuyển khoản nội bộ giữa 2 ví (`TRANSFER`) bị bỏ qua vì không đổi tổng số dư.

## 4. Đánh giá

Notebook có sẵn kết quả từng bước: [`train_risk_berka.ipynb`](../scripts/research/train_risk_berka.ipynb). Script: [`scripts/research/train_risk_berka.py`](../scripts/research/train_risk_berka.py). `RepeatedStratifiedKFold(5 fold × 10 lần, random_state=221)` — giữ tỷ lệ 11% vỡ nợ trong mọi fold; mọi lựa chọn (kể cả chọn cột cho luật 1 ngưỡng) chỉ học trên fold train.

| Phương pháp | ROC-AUC | PR-AUC (ngẫu nhiên = 0,111) |
| :-- | --: | --: |
| Luật 1 đặc trưng (chọn cột tốt nhất trên fold train) | 0,672 ± 0,063 | 0,382 ± 0,093 |
| LogisticRegression (chuẩn hóa + `class_weight="balanced"`) | 0,741 ± 0,053 | 0,384 ± 0,082 |
| HistGradientBoosting | 0,757 ± 0,068 | 0,412 ± 0,101 |
| **RandomForest (được chọn)** | **0,807 ± 0,051** | **0,470 ± 0,080** |

**Vì sao không dùng Accuracy**: 88,9% mẫu là "tốt"; đoán tất cả là tốt đã được Accuracy 88,9% mà vô dụng. ROC-AUC đo khả năng xếp hạng người rủi ro trên người an toàn; PR-AUC tập trung vào lớp hiếm (vỡ nợ).

### Ngưỡng phân loại (chọn trên xác suất out-of-fold — mô hình chưa từng thấy mẫu khi dự đoán)

| Mức | Điều kiện | Precision | Recall |
| :-- | :-- | --: | --: |
| `HIGH_RISK_BROKE` | xác suất ≥ **0,354** (ngưỡng có F1 cao nhất) | 0,350 | 0,632 |
| `WARNING` | xác suất ≥ **0,150** (bắt được ≥ 80% khoản vỡ nợ) | 0,196 | 0,803 |
| `SAFE` | xác suất < 0,150 | — | — |

Đọc kết quả: trong nhóm bị gắn `HIGH_RISK_BROKE`, 35% thật sự vỡ nợ — **gấp hơn 3 lần** tỷ lệ nền 11%.

## 5. Kết quả trên 6 sinh viên seed (`seed=221`, `reference_date=2026-11-23`)

| SV | Xác suất | Mức ML | Health Score | Lý do chính mô hình trả về |
| :-- | --: | :-- | :-- | :-- |
| 24520002 | 0,656 | `HIGH_RISK_BROKE` | 68 `WARNING` | Số dư thấp nhất chỉ 0,04 tháng thu nhập |
| 24520006 | 0,609 | `HIGH_RISK_BROKE` | 67 `WARNING` | Số dư thấp nhất 0,15 tháng thu nhập |
| 24520004 | 0,307 | `WARNING` | 46 `HIGH_RISK_BROKE` | Số dư thấp & đang giảm nhanh |
| 24520001 | 0,170 | `WARNING` | 56 `WARNING` | Số dư giảm, chi gấp đôi thu |
| 24520005 | 0,163 | `WARNING` | 52 `WARNING` | Số dư giảm, chi gấp đôi thu |
| 24520003 | 0,152 | `WARNING` | 48 `HIGH_RISK_BROKE` | Số dư giảm, chi gấp đôi thu |

**Hai tín hiệu bổ sung cho nhau**: mô hình chú trọng "đệm số dư" (24520002/06 gần cạn ví dù tiến độ ngân sách ổn); Health Score chú trọng tiến độ ngân sách tháng (24520003/04 tiêu vượt nhịp ngân sách).

## 6. Giới hạn (nói rõ khi bảo vệ)

1. **Khác miền dữ liệu (domain shift)**: người vay ở Séc 1993–1998 khác sinh viên Việt Nam về thu nhập, thói quen chi, kênh thanh toán. Đặc trưng tỷ lệ chỉ giảm bớt, không xóa được khác biệt. Ví dụ: sinh viên seed có `expense_to_income ≈ 2` (tiêu gấp đôi khoản thu ghi nhận trong 60 ngày), nằm ngoài vùng phổ biến của Berka (≈ 1).
2. **Nhãn gần đúng**: "vỡ nợ khoản vay" chỉ là đại diện cho "khó khăn tài chính".
3. **Mẫu nhỏ**: 76 ca vỡ nợ → độ lệch chuẩn ROC-AUC giữa các fold ≈ 0,05.
4. **Xác suất chưa hiệu chỉnh (calibration)**: do `class_weight="balanced_subsample"`, xác suất cao hơn tần suất thật; vì vậy hệ thống dùng **ngưỡng** chọn từ out-of-fold thay vì đọc thẳng xác suất.
5. **Phiên bản thư viện**: artifact được lưu bằng scikit-learn `1.9.1` (ghi trong manifest). Đổi phiên bản lớn thì nên huấn luyện lại.

→ Vì vậy API luôn trả `disclaimer` và giao diện phải hiển thị kết quả là **tham khảo**.

## 7. Serving trong hệ thống

```text
GET /api/v1/analytics/ml-risk/?reference_date=YYYY-MM-DD
  View (MLRiskAPIView, JWT, user_id lấy từ token — chống IDOR)
   └─ AnalyticsService.ml_risk()               3 truy vấn DB (tổng số dư, danh mục cố định, dòng tiền Thu/Chi)
       └─ MLRiskClassifier.analyze(records)    Template Method của BaseFinancialAnalyzer
            ├─ compute_risk_features()          9 đặc trưng (cùng hàm với lúc huấn luyện)
            ├─ has_enough_data()                cần ≥ 30 ngày lịch sử và có khoản thu → nếu không: INSUFFICIENT_DATA
            └─ MLModelRegistry (Singleton)      joblib.load 1 lần / process → RandomForest.predict_proba
```

- Thiếu file artifact → HTTP **503** `model_unavailable` (các API khác vẫn chạy bình thường).
- Artifact kiểm tra toàn vẹn bằng **sha256** trong manifest (test `test_artifact_matches_manifest_and_feature_contract`).
- Engine vẫn là Python thuần: model được **truyền vào** qua `ModelProvider` (Dependency Injection), unit test dùng `FakeModelProvider`.

## 8. Huấn luyện lại

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-research.txt
.\.venv\Scripts\python.exe -X utf8 scripts/research/berka_export.py     # tải dữ liệu (~10 MB)
.\.venv\Scripts\python.exe -X utf8 scripts/research/train_risk_berka.py # ~2 phút: CV + ghi artifact & manifest
.\.venv\Scripts\python.exe -m pytest tests/test_ml_risk_api.py tests/engines/test_ml_risk.py tests/engines/test_risk_features.py
```

## 9. Câu hỏi bảo vệ thường gặp

| Câu hỏi | Trả lời ngắn |
| :-- | :-- |
| Sao không dùng Deep Learning? | 682 mẫu / 76 ca dương là quá ít cho mạng nơ-ron; dữ liệu dạng bảng nhỏ thì RandomForest thường tốt hơn và giải thích được (độ quan trọng đặc trưng). |
| Sao chọn RandomForest chứ không phải LogisticRegression? | Đã so sánh công bằng bằng cùng CV: RF 0,807 vs LR 0,741. Quan hệ không tuyến tính (ví dụ số dư thấp chỉ nguy hiểm khi chi biến động mạnh) được cây quyết định bắt tốt hơn. |
| Có rò rỉ dữ liệu không? | Chỉ dùng giao dịch trước ngày vay; ngưỡng chọn trên dự đoán out-of-fold; luật baseline cũng chọn cột trên fold train. |
| Mô hình học từ người Séc thì áp cho sinh viên được không? | Không áp trực tiếp được (domain shift) — nên chỉ là tín hiệu tham khảo, dùng đặc trưng tỷ lệ để giảm khác biệt, quyết định chính vẫn dựa trên Health Score. |
| Singleton để làm gì? | `joblib.load` file ~0,8 MB tốn đọc đĩa + unpickle; nạp 1 lần / process và dùng chung cho mọi request (có `threading.Lock` chống 2 luồng nạp cùng lúc). |
