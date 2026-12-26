"""Build the IE221 report on top of the instructor's Template_IE221_New.docx.

Usage: python build_report.py <out.docx> [pages.json]
pages.json (optional) maps keys such as "hinh5" to page numbers, filled in after a first PDF pass.
"""
import copy
import json
import pathlib
import sys

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

import design_appendix

ROOT = pathlib.Path(r"d:/UIT/FOUNDATIONAL SUBJECTS/IE221-Kỹ Thuât lập trình python/ĐỒ ÁN")
TEMPLATE = ROOT / "template" / "Template_IE221_New.docx"
DIAG = ROOT / "bao_cao" / "diagrams"
SHOTS = ROOT / "bao_cao" / "screenshots"
OUT = pathlib.Path(sys.argv[1])
PAGES = json.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8")) if len(sys.argv) > 2 else {}


def pg(key):
    return str(PAGES.get(key, "…"))


doc = docx.Document(str(TEMPLATE))
body = doc.element.body
E = list(body.iterchildren())  # snapshot of the template's top-level elements (indices from inspection)

# ----------------------------------------------------------------------------- helpers
anchor = None  # insert new content before this element


def _move(el):
    anchor.addprevious(el)
    return el


def _runs(p, text, bold_all=False, italic=False, size=None, font=None, highlight=False):
    """Add text with **bold** spans."""
    parts = text.split("**")
    for i, part in enumerate(parts):
        if not part:
            continue
        r = p.add_run(part)
        r.bold = bold_all or (i % 2 == 1)
        if italic:
            r.italic = True
        if size:
            r.font.size = Pt(size)
        if font:
            r.font.name = font
            r.element.rPr.rFonts.set(qn("w:eastAsia"), font)
        if highlight or part.startswith("["):
            if part.startswith("[") and ("Thành viên" in part or "MSSV" in part or "Ngành" in part or "Nhóm" in part or "TV" in part):
                r.font.highlight_color = WD_COLOR_INDEX.YELLOW
    return p


def P(text, style="BT"):
    p = doc.add_paragraph(style=style)
    _runs(p, text)
    return _move(p._p)


def BUL(text):
    return P(text, style="- G1")


def H1(text, first=False):
    if first:
        el = copy.deepcopy(E[17])
        for r in el.findall(qn("w:r"))[1:]:
            el.remove(r)
        for bm in el.findall(qn("w:bookmarkStart")) + el.findall(qn("w:bookmarkEnd")):
            el.remove(bm)
        p = docx.text.paragraph.Paragraph(el, doc._body)
        p.add_run().add_tab()
        p.add_run(text)
        return _move(el)
    p = doc.add_paragraph(style="Heading 1")
    p.add_run().add_tab()
    p.add_run(text)
    return _move(p._p)


def H2(text):
    p = doc.add_paragraph(style="Heading 2")
    p.add_run(text)
    return _move(p._p)


def CAP(text, italic=True):
    p = doc.add_paragraph(style="BT")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run(text)
    r.italic = italic
    return _move(p._p)


def IMG(path, max_w=16.0, max_h=11.0):
    path = pathlib.Path(path)
    w, h = Image.open(path).size
    width = min(max_w, max_h * w / h)
    p = doc.add_paragraph(style="BT")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(path), width=Cm(width))
    return _move(p._p)


def FIG(path, caption, max_w=16.0, max_h=11.0, italic=True):
    if pathlib.Path(path).exists():
        IMG(path, max_w, max_h)
    else:
        P(f"[THIẾU HÌNH: {pathlib.Path(path).name}]")
    CAP(caption, italic)


def _shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def _cell_text(cell, text, bold=False, size=11, align=None, font=None):
    lines = text.split("\n")
    first = cell.paragraphs[0]
    for extra in cell.paragraphs[1:]:
        extra._p.getparent().remove(extra._p)
    for i, line in enumerate(lines):
        p = first if i == 0 else cell.add_paragraph()
        for r in list(p.runs):
            r._r.getparent().remove(r._r)
        p.style = doc.styles["Normal"]
        if p._p.pPr is not None and p._p.pPr.find(qn("w:numPr")) is not None:
            p._p.pPr.remove(p._p.pPr.find(qn("w:numPr")))
        pf = p.paragraph_format
        pf.line_spacing = 1.0
        pf.space_after = Pt(1)
        pf.space_before = Pt(1)
        pf.first_line_indent = Cm(0)
        pf.left_indent = Cm(0)
        if align is not None:
            p.alignment = align
        else:
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        _runs(p, line, bold_all=bold, size=size, font=font)


def TABLE(header, rows, widths, caption=None, split=False):
    """split=True lets a long table run over pages: header repeats, rows starting with "*" are group rows."""
    if caption:
        c = CAP(caption)
        docx.text.paragraph.Paragraph(c, doc._body).paragraph_format.keep_with_next = True
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.style = doc.styles["Table Grid"]
    t.alignment = 1
    for j, h in enumerate(header):
        cell = t.rows[0].cells[j]
        _cell_text(cell, h, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        _shade(cell, "E8EEF6")
    for i, row in enumerate(rows, start=1):
        if row[0].startswith("*") and not row[0].startswith("**"):
            c = t.rows[i].cells[0].merge(t.rows[i].cells[-1])
            _cell_text(c, row[0][1:], bold=True)
            _shade(c, "F3F3F3")
            continue
        for j, val in enumerate(row):
            if val.startswith("~"):
                _cell_text(t.rows[i].cells[j], val[1:], size=10)
            else:
                _cell_text(t.rows[i].cells[j], val)
    for r_i, row in enumerate(t.rows):
        if len(row._tr.tc_lst) == len(widths):
            for j, w in enumerate(widths):
                row.cells[j].width = Cm(w)
        # keep the whole table on one page: rows never split, every row stays with the next
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        if split and r_i == 0:
            trPr.append(OxmlElement("w:tblHeader"))
        group = len(row._tr.tc_lst) == 1 and len(widths) > 1
        if (r_i < len(t.rows) - 1) and (not split or r_i == 0 or group):
            for cell in row.cells:
                for par in cell.paragraphs:
                    par.paragraph_format.keep_with_next = True
    _move(t._tbl)
    spacer = doc.add_paragraph(style="BT")
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(0)
    _move(spacer._p)
    return t


def CODE(title, lines):
    p = doc.add_paragraph(style="BT")
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.keep_with_next = True
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    _runs(p, title, bold_all=True)
    _move(p._p)
    t = doc.add_table(rows=1, cols=1)
    t.style = doc.styles["Table Grid"]
    cell = t.rows[0].cells[0]
    _shade(cell, "F7F7F7")
    _cell_text(cell, "\n".join(lines), size=9, font="Consolas")
    cell.width = Cm(16)
    _move(t._tbl)
    sp = doc.add_paragraph(style="BT")
    _move(sp._p)


def remove(*els):
    for el in els:
        el.getparent().remove(el)


# ----------------------------------------------------------------------------- cover
def set_par_text(el, text):
    p = docx.text.paragraph.Paragraph(el, doc._body)
    runs = p.runs
    runs[0].text = text
    for r in runs[1:]:
        r._r.getparent().remove(r._r)


set_par_text(E[8], "XÂY DỰNG HỆ THỐNG BACKEND RESTFUL API QUẢN LÝ VÀ PHÂN TÍCH CHI TIÊU SINH VIÊN")
remove(E[10])  # instructor note on cover
set_par_text(E[16], "TP. HỒ CHÍ MINH – 12/2026")

cover = docx.table.Table(E[12], doc._body)
_cell_text(cover.rows[0].cells[0], "Nhóm 5", bold=True, size=14, align=WD_ALIGN_PARAGRAPH.CENTER)
_cell_text(cover.rows[1].cells[0], "Sinh viên thực hiện:", bold=True, size=13)
members = [("1", "Trương Huy Hoàng", "24520574", "Công nghệ thông tin"),
           ("2", "Phạm Nguyễn Nhật Huy", "24520691", "Công nghệ thông tin Việt Nhật"),
           ("3", "Lê Huy Hoàng", "24520541", "Công nghệ thông tin")]
for i, m in enumerate(members, start=3):
    for j, v in enumerate(m):
        _cell_text(cover.rows[i].cells[j], v, size=13,
                   align=WD_ALIGN_PARAGRAPH.CENTER if j != 1 else WD_ALIGN_PARAGRAPH.LEFT)
for r in list(cover.rows)[6:]:
    r._tr.getparent().remove(r._tr)
# widen the Ngành column so "Công nghệ thông tin Việt Nhật" stays on one line
_widths = [Cm(1.2), Cm(5.1), Cm(2.3), Cm(6.4)]
for gc, w in zip(cover._tbl.tblGrid, _widths):
    gc.set(qn("w:w"), str(int(w.twips)))
for r in list(cover.rows)[2:]:
    if len(r._tr.tc_lst) == 4:
        for c, w in zip(r.cells, _widths):
            c.width = w

for sec in doc.sections[1:]:
    for p in sec.footer.paragraphs:
        if p.runs and "Họ tên SV" in p.runs[0].text:
            p.runs[0].text = "Trương H. Hoàng – Phạm N. N. Huy – Lê H. Hoàng"

# ----------------------------------------------------------------------------- main body
anchor = E[80]
remove(*E[17:80])

H1("GIỚI THIỆU", first=True)
P("Đề tài xây dựng một hệ thống backend RESTful API giúp sinh viên quản lý tiền của mình: ghi các khoản thu chi "
  "trên nhiều ví, đặt hạn mức ngân sách theo tháng, theo dõi hóa đơn định kỳ ở ký túc xá và nhận cảnh báo khi chi "
  "tiêu chạm ngưỡng. Ngoài phần quản lý, hệ thống phân tích lịch sử chi tiêu để ước tính số ngày còn lại trước khi "
  "ví cạn, đánh dấu các khoản chi bất thường và chấm điểm sức khỏe tài chính theo tháng. Nhóm dùng Python với "
  "Django và Django REST Framework, tổ chức mã theo mô hình MVT có thêm hai tầng Service và Repository, lưu dữ liệu "
  "trên PostgreSQL và dùng Pandas, scikit-learn cho phần phân tích. Kết quả là một hệ thống gồm 7 bảng dữ liệu, "
  "22 chức năng cho hai loại người dùng (quản trị viên và sinh viên), 41 thao tác API có tài liệu trên Swagger UI "
  "và 212 ca kiểm thử tự động đều đạt.")
P("Trong đề tài này, chúng tôi tự phân tích yêu cầu và thiết kế hệ thống, không dùng đề tài hay mã nguồn mẫu nào làm nền. "
  "Các thư viện mã nguồn mở (Django, Django REST Framework, SimpleJWT, drf-spectacular, Pandas, scikit-learn) được dùng "
  "theo tài liệu chính thức [1]–[4]. Bộ dữ liệu mẫu 1.025 giao dịch của 6 sinh viên do nhóm tự tạo; riêng mô hình "
  "RandomForest được huấn luyện trên bộ dữ liệu ngân hàng công khai Berka PKDD'99 [8]. Chúng tôi có dùng công cụ AI để hỗ trợ "
  "lập kế hoạch, viết và rà soát mã nguồn, viết kiểm thử, vẽ sơ đồ và soạn báo cáo; các số liệu trong báo cáo đều lấy từ kết quả "
  "chạy chương trình. Toàn bộ mã nguồn, dữ liệu mẫu và script huấn luyện được nộp kèm báo cáo.")

H1("MÔ TẢ CƠ SỞ DỮ LIỆU")
P("Dữ liệu được tổ chức thành 7 bảng trên PostgreSQL 16 và truy cập qua Django ORM. Mọi bảng kế thừa lớp BaseModel "
  "nên có chung khóa chính kiểu UUID, thời điểm tạo, thời điểm cập nhật và cờ is_deleted. Nhóm dùng xóa mềm thay "
  "cho xóa hẳn vì một giao dịch đã xóa vẫn cần cho việc đối soát số dư và lịch sử cảnh báo. Ở mức cơ sở dữ liệu, "
  "ràng buộc CHECK chặn số dư ví âm, số tiền giao dịch hoặc hóa đơn bằng 0, tháng ngoài khoảng 1–12 và ngày đến "
  "hạn ngoài khoảng 1–31; ràng buộc UNIQUE bảo đảm một sinh viên không có hai hạn mức cho cùng một danh mục trong "
  "cùng tháng. Nhờ vậy dữ liệu sai vẫn bị chặn kể cả khi tầng ứng dụng có lỗi.")
P("Để chạy thử và đánh giá, lệnh seed_data nạp 1.025 giao dịch của 6 sinh viên trong 60 ngày từ một tệp CSV. Mỗi "
  "sinh viên có một kiểu chi tiêu khác nhau, kèm các giao dịch được gài sẵn nhãn bất thường để làm đáp án cho mục "
  "3.4. Lệnh này chạy lại nhiều lần không sinh bản ghi trùng.")
P("Quan hệ giữa 7 bảng được thể hiện trong lược đồ dưới đây [Hình 1]. Để hình dễ đọc, tên bảng được bỏ tiền tố "
  "finance_, và các cột chung kế thừa từ BaseModel cùng các cột xác thực có sẵn của Django (password, last_login, "
  "is_staff, is_superuser) không được vẽ. Ở mỗi đường nối, đầu hình chân chim là phía nhiều, hai vạch là phía đúng "
  "một, còn vòng tròn cho biết phía đó có thể không có bản ghi nào.")
FIG(DIAG / "hinh1_erd.png", "Hình 1. Lược đồ cơ sở dữ liệu của hệ thống (7 bảng)", max_h=15.3)
P("Bảng user_account là trung tâm: mỗi sinh viên có nhiều ví, nhiều giao dịch, hạn mức, "
  "hóa đơn định kỳ và cảnh báo. Mỗi giao dịch gắn với đúng một ví và tối đa một danh mục. Danh mục có cờ "
  "is_essential để tách chi thiết yếu (ăn uống, học phí, tiền phòng) khỏi chi không thiết yếu; danh mục có user_id "
  "rỗng là danh mục dùng chung, còn danh mục có user_id là danh mục riêng của sinh viên. Một cảnh báo trỏ tới hạn "
  "mức nếu do vượt ngân sách, hoặc tới giao dịch nếu do khoản chi bất thường. Kiểu dữ liệu và ràng buộc của từng cột được "
  "khai báo trong apps/finance/models.")
P("Để kiểm tra mức chuẩn hóa, nhóm xác định khóa và các phụ thuộc hàm chính của từng bảng [Bảng 1].")
TABLE(["Bảng", "Khóa và phụ thuộc hàm chính", "Chuẩn đạt"], [
    ["finance_user_account", "id; email và student_code là khóa ứng viên (UNIQUE)", "3NF"],
    ["finance_wallet", "id → user_id, name, wallet_type, balance, currency", "3NF"],
    ["finance_expense_category", "id → name, category_type, is_essential, user_id", "3NF"],
    ["finance_monthly_budget", "id; khóa ứng viên (user_id, category_id, month, year)", "3NF"],
    ["finance_expense_transaction", "id → wallet_id, amount, …; wallet_id → user_id", "2NF"],
    ["finance_recurring_bill", "id → wallet_id, due_day, …; wallet_id → user_id", "2NF"],
    ["finance_budget_alert_log", "id → budget_id, alert_type, …; budget_id → user_id", "2NF"],
], widths=[5.0, 9.0, 2.0], caption="Bảng 1. Khóa, phụ thuộc hàm và mức chuẩn hóa của 7 bảng")
P("Cả 7 bảng đều đạt 1NF vì mỗi ô chỉ chứa một giá trị nguyên tố, không có cột lặp hay danh sách gộp trong một ô. "
  "Các bảng cũng đạt 2NF: khóa chính là một cột UUID nên không thể có phụ thuộc vào một phần khóa, còn ở bảng hạn "
  "mức, số tiền phân bổ và ngưỡng cảnh báo phụ thuộc vào cả bộ (sinh viên, danh mục, tháng, năm) chứ không vào "
  "riêng thành phần nào. Bốn bảng tài khoản, ví, danh mục và hạn mức đạt 3NF vì không có cột không khóa nào xác "
  "định một cột không khóa khác.")
P("Ba bảng giao dịch, hóa đơn định kỳ và cảnh báo chỉ đạt 2NF nếu xét chặt, vì user_id suy ra được qua ví, hạn mức "
  "hoặc giao dịch liên quan (phụ thuộc bắc cầu id → wallet_id → user_id). Nhóm giữ cột này có chủ đích: mọi truy vấn "
  "của sinh viên đều lọc theo chủ sở hữu, và một điều kiện user_id có chỉ mục vừa nhanh vừa khó viết sai hơn phép nối "
  "qua bảng ví. Hơn nữa, ví của hóa đơn, hạn mức và giao dịch của cảnh báo đều có thể rỗng (SET_NULL khi bản ghi gốc "
  "bị xóa), khi đó user_id là thông tin duy nhất cho biết bản ghi thuộc về ai. Đổi lại, user_id phải luôn khớp với "
  "chủ ví, nên khi ghi giao dịch, ví được lấy bằng truy vấn lọc đồng thời theo user_id và wallet_id. Đối chiếu trên "
  "dữ liệu mẫu, không có bản ghi nào lệch chủ sở hữu ở cả ba bảng.")
P("Cột spent_amount của hạn mức không vi phạm chuẩn nào vì không phụ thuộc vào cột khác trong cùng bảng, nhưng là "
  "dữ liệu dẫn xuất từ bảng giao dịch. Vì vậy mỗi lần ghi, sửa hoặc xóa giao dịch, hệ thống tính lại cột này bằng một "
  "truy vấn SUM thay vì cộng dồn, và API xem ngân sách cũng tính lại khi đọc. Còn balance của ví là số dư hiện tại "
  "chứ không phải giá trị dẫn xuất, vì hệ thống không lưu số dư đầu kỳ; cột này được cập nhật trong cùng giao dịch "
  "cơ sở dữ liệu với mỗi thao tác ghi (mục 4.3).")

H1("CHỨC NĂNG VÀ KIỂM THỬ HỆ THỐNG")
H2("Sơ đồ chức năng")
P("Hệ thống có hai loại người dùng. Sinh viên dùng toàn bộ chức năng quản lý và phân tích trên dữ liệu của chính "
  "mình; quản trị viên xem thống kê và khóa hoặc mở tài khoản sinh viên. 22 chức năng được chia thành 5 phân hệ "
  "[Hình 2].")
FIG(DIAG / "hinh2_chuc_nang.png", "Hình 2. Sơ đồ chức năng của hệ thống", max_h=11)
P("Phân hệ xác thực và quản trị (FR-01 – FR-04) cho sinh viên đăng ký bằng email UIT, đăng nhập nhận JWT, cập nhật "
  "hồ sơ và trợ cấp tháng; quản trị viên xem thống kê và khóa tài khoản. Hai phân hệ ví tiền và danh mục (FR-05 – "
  "FR-08), giao dịch và hóa đơn định kỳ (FR-09 – FR-13) là phần ghi dữ liệu: tạo và xóa mềm ví, chuyển tiền giữa hai "
  "ví, ghi, sửa, xóa giao dịch kèm cập nhật số dư, và thanh toán hóa đơn định kỳ mỗi kỳ một lần. Phân hệ ngân sách và "
  "cảnh báo (FR-14 – FR-17) đặt hạn mức tháng và báo khi chi tiêu vượt ngưỡng (mặc định 80%) hoặc vượt 100%. Phân hệ "
  "cuối (FR-18 – FR-22) dùng dữ liệu của bốn phân hệ trên để dự báo ngày cạn ví, phát hiện chi bất thường, tính điểm "
  "sức khỏe tài chính, phân tích cơ cấu chi tiêu và xuất báo cáo CSV, Excel. Cách xử lý và API của từng chức năng được liệt "
  "kê ở Bảng 5, phụ lục thiết kế.")
P("Trong 22 chức năng, nhóm hài lòng nhất với FR-09 (ô màu cam trong Hình 2), ghi nhận một khoản chi. Chỉ với một "
  "yêu cầu POST, hệ thống phải khóa ví, kiểm tra số dư, so khoản chi với lịch sử để phát hiện bất thường, cập nhật "
  "ngân sách và sinh cảnh báo, và tất cả các bước này phải cùng thành công hoặc cùng bị hủy. Thiết kế của chức năng "
  "này được trình bày ở mục 4.3.")

H2("Các bài toán phân tích")
P("Phân hệ phân tích dùng các phương pháp tính tay được và giải thích được, vì nhóm không có dữ liệu chi tiêu có "
  "nhãn để huấn luyện và kiểm chứng một mô hình phức tạp hơn. Để dự báo ngày cạn ví, chi tiêu biến đổi 30 ngày gần "
  "nhất (đã tách khoản cố định như tiền phòng) được gom theo ngày bằng resample('D').sum(); từ 14 ngày dữ liệu trở "
  "lên, hệ thống khớp HuberRegressor [5] để lấy tốc độ chi mỗi ngày, và số ngày còn trụ bằng số dư khả dụng chia cho "
  "tốc độ này. Hàm mất mát Huber chỉ tăng tuyến tính với sai số lớn, nên một ngày mua laptop không kéo cả đường xu "
  "hướng lên.")
P("Một khoản chi bị xem là bất thường khi đồng thời có Modified Z-Score M = 0,6745·(x − trung vị)/MAD ≥ 3,5 [6], "
  "vượt rào Q3 + 1,5·IQR [7] và x ≥ 100.000 đ, so trong cùng danh mục. Nhóm dùng trung vị và MAD vì chúng không bị "
  "chính các khoản bất thường kéo lệch như trung bình và độ lệch chuẩn. Điểm sức khỏe tài chính là tổng có trọng số "
  "của tiến độ chi so với ngân sách (30%), số ngày ví còn trụ (30%), tỷ lệ chi thiết yếu (20%), tỷ lệ giao dịch bất "
  "thường (10%) và dòng tiền (10%). Từ 75 điểm là SAFE, 50–74 là WARNING, dưới 50 là HIGH_RISK_BROKE; API trả điểm "
  "từng thành phần nên có thể tính lại bằng tay. Riêng tín hiệu rủi ro bằng học máy, nhóm huấn luyện "
  "RandomForestClassifier [10] trên dữ liệu Berka (682 khoản vay, 76 vỡ nợ) với 9 đặc trưng tỷ lệ tính từ 60 ngày "
  "giao dịch; cùng một hàm tính đặc trưng được dùng khi huấn luyện và khi phục vụ API. Lưu đồ thuật toán và ví dụ tính tay nằm "
  "ở phụ lục thiết kế [Hình 25, Hình 26, Bảng 6].")

H2("Kiểm thử tự động")
P("Bộ kiểm thử viết bằng pytest và pytest-django gồm 212 ca, chạy trên cơ sở dữ liệu tạm và đạt 212/212 [Hình 15]; "
  "các ca được chia theo tầng của hệ thống [Bảng 2]. Ngoài ra, lệnh manage.py spectacular --validate --fail-on-warn "
  "cho 0 lỗi, 0 cảnh báo, tức là tài liệu API sinh từ mã nguồn hợp lệ theo chuẩn OpenAPI 3.")
TABLE(["Nhóm kiểm thử", "Số ca", "Nội dung kiểm tra chính"], [
    ["Xác thực và phân quyền", "23", "Từ chối email ngoài miền UIT, mật khẩu yếu, tự chọn quyền admin; token hết hạn trả "
     "401; tài khoản bị khóa không dùng được token cũ; sinh viên không truy cập được API quản trị."],
    ["Ví, giao dịch, ngân sách, cảnh báo", "43", "Chuyển tiền thiếu số dư thì hoàn tác cả hai ví; sửa, xóa giao dịch cập "
     "nhật lại số dư và hạn mức; cảnh báo chỉ sinh khi vừa vượt ngưỡng; hóa đơn chỉ thanh toán một lần mỗi kỳ và "
     "không dùng được ví, danh mục của sinh viên khác."],
    ["Ràng buộc dữ liệu, lớp lõi, dữ liệu mẫu", "23", "CHECK và UNIQUE chặn dữ liệu sai ở mức cơ sở dữ liệu; xóa mềm; "
     "seed_data chạy lại không sinh bản ghi trùng và số đã chi khớp với tính lại theo giờ Việt Nam."],
    ["API và service phân tích", "36", "Định dạng phản hồi, phân quyền theo chủ sở hữu, quét bất thường lặp lại cho cùng "
     "kết quả, xử lý khi thiếu tệp mô hình."],
    ["Engine Python thuần", "85", "Tính đúng trên dữ liệu tính tay được; trả INSUFFICIENT_DATA khi thiếu dữ liệu; "
     "chống chèn công thức khi xuất tệp; engine không import Django."],
    ["Hợp đồng OpenAPI", "2", "Tài liệu Swagger khớp với serializer và mã lỗi thật."],
], widths=[4.2, 1.4, 10.4], caption="Bảng 2. Phạm vi kiểm thử tự động")

H2("Đánh giá các bài toán phân tích")
P("Ba bài toán ở mục 3.2 được đánh giá định lượng bằng script đi kèm mã nguồn (scripts/evaluate_burn_rate.py, "
  "scripts/evaluate_anomaly_seed.py) [Bảng 3]; đáp án cho bài toán phát hiện bất thường là 18 giao dịch được gài "
  "nhãn trong dữ liệu mẫu.")
TABLE(["Bài toán", "Cách đánh giá", "Kết quả"], [
    ["Dự báo ngày cạn ví", "Backtest trên 6 sinh viên: 23 ngày đầu để ước lượng, 7 ngày sau để kiểm tra; so 4 phương "
     "pháp theo sai số tuyệt đối trung bình (MAE).", "MAE trung bình (đ/ngày): Huber 282.184; EWM 282.438; tuyến "
     "tính 287.108; trung bình 291.895. Huber tốt nhất ở 4/6 sinh viên."],
    ["Phát hiện bất thường", "Đối chiếu với 18 giao dịch gài nhãn trong 861 khoản chi biến đổi của 6 sinh viên.",
     "Đánh dấu 20 khoản: đúng 18, sai 2, sót 0. Precision 0,90; Recall 1,00; F1 0,95."],
    ["Rủi ro tài chính (RandomForest)", "Kiểm chứng chéo phân tầng 5 phần × 10 lần trên 682 khoản vay Berka.",
     "ROC-AUC 0,807 ± 0,051, so với Logistic Regression 0,741 và luật một ngưỡng 0,672."],
], widths=[3.6, 6.2, 6.2], caption="Bảng 3. Kết quả đánh giá các bài toán phân tích")
P("Các con số trên cần được đọc đúng phạm vi. Huber chỉ thấp hơn EWM khoảng 250 đ/ngày; ưu điểm của Huber là không "
  "bị kéo lệch bởi ngày chi đột biến, còn sai số khoảng 280.000 đ/ngày cho thấy ngày cạn ví chỉ nên xem là ước "
  "lượng. Nhãn bất thường do nhóm gài vào dữ liệu mẫu, nên kết quả cho thấy bộ phát hiện chạy đúng thiết kế chứ "
  "chưa phải độ chính xác trên dữ liệu thật; hai khoản đánh dấu sai là chi tiêu hợp lý nhưng lớn hơn thói quen "
  "(đóng quỹ câu lạc bộ, mua cáp sạc). RandomForest vượt hai phương pháp đối chứng nhưng học từ khách vay ngân hàng, "
  "khác miền với chi tiêu sinh viên, nên chỉ hiển thị như tín hiệu tham khảo.")

H1("THIẾT KẾ HỆ THỐNG")
H2("Kiến trúc phân tầng")
P("Django tổ chức ứng dụng theo mô hình MVT (Model, View, Template). Nếu đặt toàn bộ nghiệp vụ trong View, các hàm "
  "xử lý tiền và các thuật toán phân tích sẽ khó kiểm thử riêng và khó dùng lại. Vì vậy nhóm giữ MVT nhưng tách "
  "thêm ba tầng Service, Repository và Engine, tô màu cam trong sơ đồ dưới đây [Hình 3].")
FIG(DIAG / "hinh3_kien_truc.png", "Hình 3. Kiến trúc phân tầng MVT mở rộng", max_h=8.7)
P("Một yêu cầu HTTP đi qua urls.py đến View. Với các API nghiệp vụ, View chỉ kiểm tra quyền (IsAdmin, "
  "IsStudentOwner), gọi Serializer để kiểm tra dữ liệu vào rồi chuyển việc cho Service. Service chứa nghiệp vụ và "
  "quyết định phạm vi của giao dịch cơ sở dữ liệu. Repository gom các truy vấn ORM: select_related để tránh truy vấn "
  "lặp N+1, select_for_update để khóa dòng và aggregate để tính tổng ngay trong cơ sở dữ liệu. Engine gồm các lớp "
  "phân tích viết bằng Python thuần, nhận dữ liệu dạng danh sách bản ghi và không import Django, nên kiểm thử được "
  "mà không cần cơ sở dữ liệu. Ba khung nét đứt cho thấy cách ánh xạ về MVT: phần M gồm models, repositories, "
  "services và engines; phần V gồm views và urls; phần T gồm serializers (định dạng JSON trả về) và template "
  "dashboard.html. So với MVC, View của Django đóng vai Controller, phần T đóng vai View. "
  "Quy tắc này chưa được áp dụng tuyệt đối: các API hồ sơ, quản trị, danh mục và thông tin hóa đơn "
  "định kỳ xử lý ngay trong View qua serializer hoặc ORM, vì chỉ đọc hoặc sửa một bảng; trang dashboard cũng tự tìm "
  "tài khoản cần hiển thị. Riêng mọi thao tác làm thay đổi số dư ví đều đi qua Service.")

H2("Sơ đồ lớp và mẫu thiết kế")
P("Để dễ đọc, sơ đồ lớp được tách thành hai hình. Hình đầu tiên trình bày các lớp của cả năm phân hệ theo chuỗi "
  "View, Service, Repository, Model, mỗi lớp chỉ ghi những thuộc tính và phương thức chính [Hình 4].")
FIG(DIAG / "hinh4_so_do_lop_phan_he.png", "Hình 4. Sơ đồ lớp của các phân hệ", max_h=13.3)
P("Bảy model kế thừa BaseModel nên có chung khóa UUID và cách xóa mềm; các cột riêng đã có ở Hình 1. Ba repository kế "
  "thừa lớp tổng quát BaseRepository, mỗi lớp gắn với một model chính; riêng BudgetRepository phụ trách thêm danh mục, "
  "hóa đơn định kỳ và cảnh báo. Mỗi service nhận repository qua hàm khởi tạo nên có thể thay bằng đối tượng giả khi "
  "kiểm thử. TransactionService gọi BudgetService để cập nhật hạn mức, rồi BudgetService gọi BudgetAlertService để xét "
  "ngưỡng cảnh báo. Phân hệ xác thực không có service riêng: View làm việc với UserAccount qua serializer, còn quyền "
  "truy cập do IsAdmin và IsStudentOwner kiểm tra. Sơ đồ đầy đủ của từng phân hệ nằm ở phụ lục thiết kế [Hình 17 – Hình 21].")
P("Phần phân tích áp dụng lập trình hướng đối tượng rõ nhất nên được vẽ riêng [Hình 5]. Hình chỉ giữ các thành phần "
  "cần để thấy mẫu thiết kế; ModelRegistry, lớp cha của MLModelRegistry, được lược bớt.")
FIG(DIAG / "hinh5_so_do_lop_phan_tich.png", "Hình 5. Sơ đồ lớp tầng phân tích và các mẫu thiết kế", max_h=9.3)
P("Template Method [9] nằm ở lớp trừu tượng BaseFinancialAnalyzer (màu xanh ngọc, tên in nghiêng). Phương thức "
  "analyze() được đánh dấu @final và cố định trình tự: kiểm tra đầu vào, preprocess, has_enough_data, rồi compute "
  "hoặc insufficient_result. Bốn lớp con chỉ cài đặt bốn bước trừu tượng, nên khi thiếu dữ liệu cả bốn đều trả "
  "trạng thái INSUFFICIENT_DATA theo cùng một cách thay vì đưa ra con số không có cơ sở.")
P("Strategy xuất hiện ở hai lớp cơ sở màu cam. FinancialHealthScorer dùng SavingStrategy, chọn "
  "BalancedEarlyMonthStrategy khi mức rủi ro là SAFE và EmergencyEndOfMonthStrategy trong các trường hợp còn lại; "
  "BaseReportExporter có hai cài đặt CSV và Excel, cả hai đều làm sạch những ô bắt đầu bằng =, +, -, @ để tránh chèn "
  "công thức khi mở tệp bằng Excel. Hai lớp màu vàng thể hiện Protocol và Singleton: MLModelRegistry nạp tệp mô hình "
  ".joblib một lần cho mỗi tiến trình, còn MLRiskClassifier chỉ phụ thuộc vào giao diện ModelProvider nên khi kiểm "
  "thử có thể truyền vào một mô hình giả. Tính đóng gói được giữ bằng cách đặt tiền tố _ cho thuộc tính và chỉ cho "
  "đọc qua @property; kết quả trả về là dataclass bất biến, nên tầng View không sửa được kết quả do engine tính ra.")

H2("Luồng ghi nhận một khoản chi")
P("Trình tự xử lý khi sinh viên gửi yêu cầu POST /api/v1/transactions/ để ghi một khoản chi, chức năng nhóm đánh "
  "giá cao nhất ở mục 3.1, được mô tả trong sơ đồ tuần tự sau [Hình 6].")
FIG(DIAG / "hinh6_tuan_tu_giao_dich.png", "Hình 6. Sơ đồ tuần tự ghi nhận một khoản chi", max_h=9.4)
P("Khung critical bao toàn bộ phần việc nằm trong một giao dịch cơ sở dữ liệu (@transaction.atomic). Bước đầu tiên "
  "khóa dòng ví bằng SELECT … FOR UPDATE: nếu hai yêu cầu chi tiền cùng lúc trên một ví, yêu cầu sau phải chờ yêu "
  "cầu trước kết thúc mới đọc được số dư, nên không xảy ra trường hợp cả hai cùng thấy đủ tiền rồi cùng trừ. Khung "
  "alt tách hai nhánh: nếu số dư không đủ, giao dịch bị hủy và API trả mã 400 (ngoại lệ "
  "InsufficientBalanceException); nếu đủ, các bước còn lại chạy tiếp và chỉ được ghi nhận khi ra khỏi khung critical. Số tiền dùng kiểu Decimal ở mọi bước để tránh sai số dấu phẩy động.")
P("Khoản chi mới được SpendingAnomalyDetector so với lịch sử trước khi lưu, nên chính khoản đó không làm lệch trung "
  "vị dùng để so sánh. Sau khi lưu, BudgetService tính lại số đã chi của hạn mức tháng và chỉ tạo cảnh báo khi mức "
  "sử dụng vừa vượt qua ngưỡng (ví dụ từ 79% lên 81%). Vì vậy một sinh viên đã ở mức 85% sẽ không nhận thêm cảnh báo "
  "trùng sau mỗi khoản chi tiếp theo, còn một khoản chi lớn vượt cả 80% lẫn 100% sẽ sinh đủ hai cảnh báo. Kết quả chạy thật "
  "nằm ở [Hình 9 – Hình 12]; luồng chuyển tiền, trả hóa đơn và xét cảnh báo ở [Hình 22 – Hình 24].")

H2("Kỹ thuật lập trình Python đã áp dụng")
P("Về hướng đối tượng, BaseFinancialAnalyzer và BaseReportExporter là lớp trừu tượng (ABC, @abstractmethod), nên Python không cho tạo đối "
  "tượng nếu lớp con còn thiếu phương thức. BaseRepository là lớp generic (TypeVar, Generic): các hàm tạo, sửa, xóa mềm viết một lần và dùng "
  "cho cả ba repository. ModelProvider là Protocol, nên mô hình giả trong kiểm thử chỉ cần có đúng phương thức, không phải kế thừa.")
P("Decorator tách phần việc lặp lại khỏi nghiệp vụ: @transaction.atomic gói cả hàm vào một giao dịch cơ sở dữ liệu, @extend_schema "
  "sinh tài liệu API. Các engine tính bằng phép toán vector của pandas (groupby().transform(), resample(), ewm()) thay cho vòng lặp, còn "
  "ModelRegistry dùng threading.Lock để nhiều luồng không cùng nạp một mô hình.")

H1("KIẾN TRÚC TRIỂN KHAI")
P("Hệ thống được đóng gói bằng Docker Compose với hai container [Hình 7].")
FIG(DIAG / "hinh7_trien_khai.png", "Hình 7. Kiến trúc triển khai bằng Docker Compose", max_h=4.6)
P("Container db chạy PostgreSQL 16, dữ liệu nằm trong volume nên không mất khi khởi động lại; cổng 5432 bên trong "
  "được mở ra máy chủ ở cổng 5433 để không trùng với PostgreSQL cài sẵn trên Windows. Container web chỉ khởi động "
  "khi db đã vượt qua kiểm tra pg_isready, sau đó chạy lần lượt migrate, seed_data và runserver ở cổng 8000. Tệp "
  "mô hình risk_rf_berka.joblib được huấn luyện ngoại tuyến bằng một script riêng; lúc chạy, web chỉ đọc tệp này. Khi máy không bật Docker, cấu hình tự chuyển "
  "sang SQLite.")

H1("KẾT LUẬN")
P("Đồ án đã xây dựng được một backend RESTful API bằng Django và Django REST Framework cho bài toán quản lý chi "
  "tiêu của sinh viên, gồm 7 bảng dữ liệu, 22 chức năng, 41 thao tác API và 212 ca kiểm thử tự động đều đạt. Nhóm "
  "giữ mô hình MVT của Django, tách thêm tầng Service và Repository, và gom phần phân tích vào các lớp Python thuần "
  "áp dụng Template Method, Strategy và Singleton. Chức năng nhóm hài lòng nhất là ghi nhận khoản chi (mục 4.3), nơi "
  "việc khóa ví, phát hiện bất thường, cập nhật ngân sách và sinh cảnh báo diễn ra trong cùng một giao dịch cơ sở "
  "dữ liệu.")
P("Hạn chế lớn nhất là dữ liệu đánh giá chủ yếu do nhóm mô phỏng, nên các số đo ở Bảng 3 chưa phản ánh chi tiêu "
  "thật của sinh viên; mô hình RandomForest học từ người vay ngân hàng ở Séc nên chỉ mang tính tham khảo. Giao dịch "
  "còn phải nhập tay, và trang dashboard mới hiển thị chỉ số dạng thẻ, chưa có biểu đồ, chưa yêu cầu đăng nhập nên "
  "hiện chỉ phù hợp để trình diễn.")

# ----------------------------------------------------------------------------- references
refs = [
    "Django Software Foundation, Django documentation (phiên bản 5.1). Link: https://docs.djangoproject.com/en/5.1/ "
    "(Ngày truy cập 22/12/2026).",
    "Encode OSS Ltd., Django REST framework documentation. Link: https://www.django-rest-framework.org/ "
    "(Ngày truy cập 22/12/2026).",
    "The pandas development team, pandas documentation. Link: https://pandas.pydata.org/docs/ "
    "(Ngày truy cập 22/12/2026).",
    "F. Pedregosa, G. Varoquaux, A. Gramfort và cộng sự, Scikit-learn: Machine Learning in Python, Journal of "
    "Machine Learning Research 12, 2011.",
    "P. J. Huber, Robust Estimation of a Location Parameter, The Annals of Mathematical Statistics 35(1), 1964.",
    "B. Iglewicz, D. C. Hoaglin, How to Detect and Handle Outliers, ASQC Quality Press, 1993.",
    "J. W. Tukey, Exploratory Data Analysis, Addison-Wesley, 1977.",
    "P. Berka, Guide to the Financial Data Set, PKDD'99 Discovery Challenge, 1999. "
    "Link: https://relational.fel.cvut.cz/dataset/Financial (Ngày truy cập 22/12/2026).",
    "E. Gamma, R. Helm, R. Johnson, J. Vlissides, Design Patterns: Elements of Reusable Object-Oriented Software, "
    "Addison-Wesley, 1994.",
    "L. Breiman, Random Forests, Machine Learning 45, 2001.",
]
set_par_text(E[81], "TÀI LIỆU THAM KHẢO")
anchor = E[83]
for ref in refs:
    el = copy.deepcopy(E[83])
    set_par_text(el, ref)
    _move(el)
remove(E[82], E[83], E[84], E[85], E[86])

# ----------------------------------------------------------------------------- appendix: task assignment
remove(E[89])
tasks = [
    ("1", "Trương Huy Hoàng\n(nhóm trưởng)",
     "Khởi tạo Django/DRF, PostgreSQL và Git workflow. Xây dựng Core, seed data và RBAC dùng chung. Phát triển Analytics "
     "Engine, Burn-rate Forecaster, Anomaly Detector, Financial Health Score và mô hình Random Forest. Tích hợp hệ thống "
     "và tổng hợp báo cáo."),
    ("2", "Phạm Nguyễn Nhật Huy",
     "Vẽ Class Diagram và sơ đồ kiến trúc. Cấu hình OpenAPI/Swagger, chuẩn hóa API contract. Phát triển các module Auth/IAM "
     "(JWT), Budget và Budget Alert. Dùng Pytest kiểm thử Auth, Budget, RBAC và Analytics. Hoàn thiện Postman Collection và "
     "Environment cho 41 API."),
    ("3", "Lê Huy Hoàng",
     "Thiết kế ERD, chuẩn hóa CSDL và xây dựng Django Models, migrations. Phát triển các module Wallet, Transaction và "
     "Recurring Bill. Đồng bộ số dư ví, ngân sách và xử lý thanh toán. Viết Pytest kiểm thử các module phụ trách."),
]
t = docx.table.Table(E[90], doc._body)
for i, (stt, name, task) in enumerate(tasks, start=1):
    _cell_text(t.rows[i].cells[0], stt, align=WD_ALIGN_PARAGRAPH.CENTER, size=12)
    _cell_text(t.rows[i].cells[1], name, size=12)
    _cell_text(t.rows[i].cells[2], "\n".join("- " + x.rstrip(".") + "." for x in task.split(". ")), size=12)
remove(*E[91:137])

# ----------------------------------------------------------------------------- appendix: result summary
set_par_text(E[138], "PHỤ LỤC TÓM TẮT KẾT QUẢ")
s = docx.table.Table(E[139], doc._body)
summary = [
    ("Chủ đề", "Web API Application: Backend RESTful API Server (Django REST Framework), kèm một trang dashboard HTML."),
    ("Giải pháp lập trình", "MVT của Django, mở rộng thêm tầng Service, Repository và tầng Engine phân tích viết bằng "
     "Python thuần."),
    ("Các loại user", "Quyền admin:\nUser: admin@uit.edu.vn\nPass: Admin@123\nQuyền sinh viên:\n"
     "User: 24520001@gm.uit.edu.vn (đến 24520006@gm.uit.edu.vn)\nPass: Student@123"),
    ("Số lượng chức năng", "22 chức năng, chia thành 5 phân hệ (Hình 2, mục 3.1, trang " + pg("hinh2") + "; mô tả "
     "từng chức năng ở Bảng 5, phụ lục thiết kế)."),
    ("Chức năng hài lòng nhất", "FR-09 Ghi nhận khoản chi: khóa ví, kiểm tra số dư, phát hiện bất thường, cập nhật "
     "ngân sách và sinh cảnh báo trong một giao dịch nguyên tử. Sơ đồ tuần tự tại Hình 6, mục 4.3, trang "
     + pg("hinh6") + "."),
    ("Số lượng các API", "41 thao tác API (cặp phương thức và đường dẫn), không tính 6 đường dẫn bí danh giữ để tương "
     "thích ngược. Xem trên Swagger UI: /api/schema/swagger/, danh sách ở Bảng 5."),
    ("API hài lòng nhất", "1. POST /api/v1/transactions/: ghi khoản chi (Hình 6, mục 4.3, trang "
     + pg("hinh6") + "; Hình 9 – Hình 12).\n2. GET /api/v1/analytics/burn-rate/: dự báo ngày cạn ví (mục 3.2, trang " + pg("muc32") + "; Hình 13).\n3. POST /api/v1/wallets/transfer/: chuyển tiền giữa hai ví, tránh deadlock "
     "(Hình 22)."),
    ("Thuật toán phân tích", "Dự báo ngày cạn ví bằng HuberRegressor; phát hiện bất thường bằng Modified Z-Score kết "
     "hợp IQR; điểm sức khỏe 5 thành phần; RandomForest tham khảo. Kết quả kiểm chứng tại Bảng 3, mục 3.4, trang "
     + pg("bang3") + "."),
    ("Cơ sở dữ liệu", "PostgreSQL 16, 7 bảng đạt tối thiểu 2NF, bốn bảng đạt 3NF (mục 2: Hình 1 trang " + pg("hinh1") + ", Bảng 1 trang " + pg("bang1") + "); dữ liệu mẫu 1.025 giao dịch "
     "của 6 sinh viên."),
    ("Kiểm thử", "Có. Kiểm thử tự động bằng pytest: unit test cho engine, integration test cho service và API, kiểm "
     "thử ràng buộc cơ sở dữ liệu và hợp đồng OpenAPI. Kết quả 212/212 ca đạt (Bảng 2, mục 3.3; Hình 15; kịch bản demo ở Bảng 4)."),
]
for i, (k, v) in enumerate(summary, start=1):
    _cell_text(s.rows[i].cells[0], str(i), align=WD_ALIGN_PARAGRAPH.CENTER, size=12)
    _cell_text(s.rows[i].cells[1], k, size=12)
    _cell_text(s.rows[i].cells[2], v, size=12)

# ----------------------------------------------------------------------------- appendix: figures
set_par_text(E[143], "Phụ lục này là các hình chụp khi chạy hệ thống trên máy của nhóm với dữ liệu mẫu. Kịch bản demo và kết quả đúng "
             "của từng bước được tóm tắt trong Bảng 4; các hình bên dưới minh họa những bước chính.")
docx.text.paragraph.Paragraph(E[143], doc._body).runs[0].bold = False
anchor = E[155]
remove(*E[144:155])
TABLE(["STT", "Thao tác", "API", "Kết quả đúng"], [
    ("1", "Đăng ký, cố gửi kèm role = ADMIN", "POST /auth/register/", "201, vai trò vẫn là STUDENT"),
    ("2", "Đăng ký bằng địa chỉ gmail", "POST /auth/register/", "400, chỉ nhận email trường"),
    ("3", "Đăng nhập", "POST /auth/login/", "200, trả JWT"),
    ("4", "Tạo ví 2.000.000 đ và ngân sách ăn uống 500.000 đ, ngưỡng 80%", "POST /wallets/\nPOST /budgets/", "201"),
    ("5", "Chi 350.000 đ (70% ngân sách)", "POST /transactions/", "201, chưa có cảnh báo"),
    ("6", "Chi thêm 60.000 đ (82%)", "POST /transactions/\nGET /alerts/", "201, sinh đúng một cảnh báo WARNING_80"),
    ("7", "Chi 5.000.000 đ khi ví còn 1.590.000 đ", "POST /transactions/", "400, số dư giữ nguyên"),
    ("8", "Sinh viên 24520001 chi 1.500.000 đ ăn uống", "POST /transactions/", "201, is_anomaly = true"),
    ("9", "Dự báo lại sau khoản chi ở bước 8", "GET /analytics/burn-rate/", "Huber giữ 142.168 đ/ngày; trung bình tăng từ 283.733 lên 333.733"),
    ("10", "Gọi không có token; xem ví của người khác; sinh viên gọi API quản trị", "GET /wallets/\nGET /wallets/{id}/\nGET /admin/users/", "401\n404\n403"),
    ("11", "Quản trị viên khóa tài khoản, sinh viên dùng lại token cũ", "PATCH /admin/users/{id}/toggle-status/\nGET /users/me/", "200\n401"),
], widths=[1.1, 5.7, 4.7, 4.5], caption="Bảng 4. Kịch bản demo và kết quả đúng (API có tiền tố /api/v1)")
P("Giao diện Swagger UI liệt kê các API theo 5 nhóm chức năng, sinh tự động từ mã nguồn bằng drf-spectacular [Hình 8].")
FIG(SHOTS / "p1_swagger.png", "Hình 8. Giao diện Swagger UI của hệ thống", max_h=8, italic=False)
P("Ở bước 6, sinh viên chi thêm 60.000 đ bằng POST /transactions/ ngay trên Swagger UI [Hình 9].")
FIG(SHOTS / "d1_ghi_khoan_chi.png", "Hình 9. Ghi nhận một khoản chi thành công", max_h=9.5, italic=False)
P("Khoản chi được lưu với mã 201. Hệ thống tự chấm is_anomaly và anomaly_score, người gửi không truyền hai trường này. Cùng lúc đó ngân "
  "sách được tính lại và cảnh báo xuất hiện trong hộp thư [Hình 10].")
FIG(SHOTS / "d2_canh_bao.png", "Hình 10. Cảnh báo ngân sách sinh ra từ khoản chi vừa ghi", max_h=6.5, italic=False)
P("Cảnh báo trỏ đúng tới giao dịch ở Hình 9 và ghi rõ 410.000/500.000 đ (82%). Ở bước 7, sinh viên thử chi nhiều hơn số tiền trong ví [Hình 11].")
FIG(SHOTS / "d3_khong_du_tien.png", "Hình 11. Từ chối khoản chi vượt số dư ví", max_h=7.5, italic=False)
P("API trả mã 400 với error_code là insufficient_balance; giao dịch bị hủy nên số dư vẫn là 1.590.000 đ. Ở bước 8, một khoản ăn uống 1.500.000 đ "
  "bị gắn cờ ngay khi ghi [Hình 12].")
FIG(SHOTS / "d4_bat_thuong.png", "Hình 12. Khoản chi bất thường bị gắn cờ khi ghi", max_h=9.5, italic=False)
P("Điểm bất thường là 109,49, vượt xa ngưỡng 3,5, vì sinh viên này thường chỉ chi vài chục nghìn đồng cho mỗi lần ăn uống.")
P("Kết quả gọi GET /api/v1/analytics/burn-rate/ bằng tài khoản sinh viên 24520001 ngay trên Swagger UI [Hình 13]. "
  "Phản hồi cho biết phương pháp được chọn (huber_daily_trend), tốc độ chi 142.168 đ/ngày, số dư còn đủ trong 28 ngày (đến 22/01/2027) và kết quả của cả 4 phương pháp để đối chiếu.")
FIG(SHOTS / "p2_burn_rate_swagger.png", "Hình 13. Kết quả gọi API dự báo ngày cạn ví", max_h=12, italic=False)
P("Trang dashboard của sinh viên 24520001 hiển thị số dư, tốc độ chi, ngày dự kiến cạn ví, điểm sức khỏe "
  "tài chính và khuyến nghị từ SavingStrategy [Hình 14].")
FIG(SHOTS / "p3_dashboard_crop.png", "Hình 14. Trang dashboard của sinh viên", max_h=9, italic=False)
P("Kết quả chạy toàn bộ ca kiểm thử bằng pytest: 212 ca đều đạt [Hình 15].")
FIG(SHOTS / "p4_pytest.png", "Hình 15. Kết quả chạy bộ kiểm thử tự động", max_h=12, italic=False)
P("Mỗi dòng là một tệp kiểm thử, mỗi dấu chấm là một ca đạt; dòng cuối cho biết tổng số ca đạt và thời gian chạy.")

# ----------------------------------------------------------------------------- appendix: code
set_par_text(E[157], "Phụ lục trích ba đoạn mã tiêu biểu cho các nội dung đã trình bày ở mục 4.2 và 4.3.")
docx.text.paragraph.Paragraph(E[157], doc._body).runs[0].bold = False
anchor = body.find(qn("w:sectPr"))
CODE("Đoạn 1. Template Method trong BaseFinancialAnalyzer (apps/finance/engines/base_analyzer.py)", [
    "@final",
    "def analyze(self, records) -> TResult:",
    "    \"\"\"Template Method: cố định pipeline, lớp con không override.\"\"\"",
    "    df = validate_transactions(records, self.required_columns, tz=self._tz)",
    "    df = self.preprocess(df)",
    "    if not self.has_enough_data(df):",
    "        return self.insufficient_result(df)",
    "    return self.compute(df)",
    "",
    "@abstractmethod",
    "def preprocess(self, df: pd.DataFrame) -> pd.DataFrame: ...",
    "@abstractmethod",
    "def has_enough_data(self, df: pd.DataFrame) -> bool: ...",
    "@abstractmethod",
    "def insufficient_result(self, df: pd.DataFrame) -> TResult: ...",
    "@abstractmethod",
    "def compute(self, df: pd.DataFrame) -> TResult: ...",
])
CODE("Đoạn 2. Ghi nhận khoản chi trong một giao dịch nguyên tử (apps/finance/services/transaction_service.py, rút gọn)", [
    "@transaction.atomic",
    "def record_transaction(self, user_id, validated_data):",
    "    locked_wallet = self.wallet_repo.get_user_wallet_by_id(",
    "        user_id=user_id, wallet_id=wallet_obj.id,",
    "        for_update=True)                              # SELECT ... FOR UPDATE",
    "    if tx_type == ExpenseTransaction.TransactionType.EXPENSE:",
    "        if locked_wallet.balance < amount:",
    "            raise InsufficientBalanceException(...)   # HTTP 400, rollback",
    "        historical_records = self.transaction_repo.get_expense_history(",
    "            user_id=user_id, tz=VN_TZ)",
    "        detector = SpendingAnomalyDetector(",
    "            reference_date=local_tx_date, tz=VN_TZ,",
    "            fixed_category_ids=fixed_category_ids)",
    "        eval_res = detector.evaluate_candidate(historical_records, candidate)",
    "        locked_wallet.balance -= amount",
    "    locked_wallet.save(update_fields=[\"balance\", \"updated_at\"])",
    "    tx_instance = self.transaction_repo.create(",
    "        ..., is_anomaly=eval_res.is_anomaly,",
    "        anomaly_score=eval_res.anomaly_score)",
    "    if tx_type == ExpenseTransaction.TransactionType.EXPENSE:",
    "        self.budget_service.sync_budgets_on_expense(expense_tx=tx_instance)",
    "        if eval_res.is_anomaly:",
    "            self.budget_repo.create_alert(",
    "                ..., alert_type=BudgetAlertLog.AlertType.ANOMALY)",
    "    return tx_instance",
])
CODE("Đoạn 3. Chỉ cảnh báo khi vừa vượt ngưỡng (apps/finance/services/budget_alert_service.py, rút gọn)", [
    "before = self.usage_pct(previous_spent, previous_allocated)",
    "after = self.usage_pct(budget.spent_amount, budget.allocated_amount)",
    "threshold = Decimal(budget.alert_threshold_pct)",
    "crossed_warning = before < previous_threshold and after >= threshold",
    "crossed_limit = before < Decimal(\"100\") <= after",
    "if threshold < Decimal(\"100\") and crossed_warning:",
    "    alerts.append(self.budget_repo.create_alert(",
    "        ..., alert_type=BudgetAlertLog.AlertType.WARNING_80))",
    "# Hai nhánh độc lập vì một khoản chi có thể vượt cả hai mốc.",
    "if crossed_limit:",
    "    alerts.append(self.budget_repo.create_alert(",
    "        ..., alert_type=BudgetAlertLog.AlertType.CRITICAL))",
])


# ----------------------------------------------------------------------------- appendix: detailed design
def HEAD(text):
    el = copy.deepcopy(E[156])
    set_par_text(el, text)
    docx.text.paragraph.Paragraph(el, doc._body).paragraph_format.page_break_before = True
    return _move(el)


def SUB(text):
    p = doc.add_paragraph(style="BT")
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(8)
    p.add_run(text).bold = True
    return _move(p._p)


design_appendix.write(P, HEAD, SUB, FIG, TABLE, DIAG)

doc.core_properties.title = "Báo cáo đồ án IE221"
doc.core_properties.author = "Nhóm 5"
doc.core_properties.last_modified_by = "Nhóm 5"
doc.save(str(OUT))
print("saved", OUT)
