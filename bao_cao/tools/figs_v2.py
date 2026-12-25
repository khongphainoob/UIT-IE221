"""Redraw report figures (Hình 1-7) in the instructor's template style.

Flat draw.io / SQL Server look: blue #0078D7 table headers with white bold names, draw.io palette for
other boxes, black connectors, no in-figure legend. Canvas ~840 px wide so 14-15 px text prints at ~8 pt
when the figure is 16 cm wide.

Usage: python figs_v2.py <out_dir>
"""
import html
import pathlib
import sys

from playwright.sync_api import sync_playwright

OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "figs_v2")
OUT.mkdir(parents=True, exist_ok=True)

SANS = "'Segoe UI', Arial, sans-serif"
MONO = "Consolas, 'Courier New', monospace"
BLUE = "#0078D7"
INK = "#1A1A1A"
PAL = {  # draw.io standard fills
    "blue": ("#DAE8FC", "#6C8EBF"),
    "teal": ("#B0E3E6", "#0E8088"),
    "orange": ("#FFE6CC", "#D79B00"),
    "green": ("#D5E8D4", "#82B366"),
    "yellow": ("#FFF2CC", "#D6B656"),
    "gray": ("#F5F5F5", "#666666"),
    "white": ("#FFFFFF", "#6C8EBF"),
}


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.el = w, h, []

    # ------------------------------------------------------------------ primitives
    def rect(self, x, y, w, h, fill="#fff", stroke=INK, sw=1.3, rx=0, dash=False):
        d = ' stroke-dasharray="6 4"' if dash else ""
        self.el.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
                       f'stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def text(self, x, y, s, size=15, weight=400, anchor="start", fill=INK, family=SANS, italic=False,
             underline=False, bg=False):
        st = ' font-style="italic"' if italic else ""
        ud = ' text-decoration="underline"' if underline else ""
        if bg:
            w = len(s) * size * 0.56 + 8
            x0 = x - (w / 2 if anchor == "middle" else (w - 4 if anchor == "end" else 4))
            self.el.append(f'<rect x="{x0:.1f}" y="{y - size:.1f}" width="{w:.1f}" height="{size * 1.3:.1f}" fill="#fff"/>')
        self.el.append(f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" font-weight="{weight}" '
                       f'text-anchor="{anchor}" fill="{fill}"{st}{ud}>{html.escape(s)}</text>')

    def line(self, pts, end=None, start=None, dash=False, sw=1.4, color=INK):
        d = "M " + " L ".join(f"{x} {y}" for x, y in pts)
        me = f' marker-end="url(#{end})"' if end else ""
        ms = f' marker-start="url(#{start})"' if start else ""
        da = ' stroke-dasharray="6 4"' if dash else ""
        self.el.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{da}{me}{ms}/>')

    # ------------------------------------------------------------------ composites
    def box(self, x, y, w, h, lines, pal="blue", dash=False, rx=4, align="middle", fill=None, stroke=None):
        f, s = PAL[pal]
        self.rect(x, y, w, h, fill or f, stroke or s, 1.4, rx, dash)
        hs = [ln.get("size", 15) * 1.32 for ln in lines]
        cy = y + (h - sum(hs)) / 2
        for ln, lh in zip(lines, hs):
            cy += lh
            tx = x + w / 2 if align == "middle" else x + 12
            self.text(tx, cy - lh * 0.27, ln["t"], ln.get("size", 15), ln.get("w", 400), align,
                      ln.get("fill", INK), ln.get("f", SANS), ln.get("i", False))

    def label(self, x, y, s, size=14, anchor="middle", italic=False, family=SANS):
        self.text(x, y, s, size, 400, anchor, INK, family, italic, bg=True)

    def er_end(self, x, y, dx, dy, kind):
        """ER glyph at table edge point (x, y); (dx, dy) unit vector pointing away from the table."""
        px, py = -dy, dx

        def seg(a, b, c, d):
            self.el.append(f'<line x1="{a:.1f}" y1="{b:.1f}" x2="{c:.1f}" y2="{d:.1f}" stroke="{INK}" stroke-width="1.4"/>')

        def bar(t):
            cx, cy = x + dx * t, y + dy * t
            seg(cx + px * 7, cy + py * 7, cx - px * 7, cy - py * 7)

        def circ(t):
            cx, cy = x + dx * t, y + dy * t
            self.el.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.5" fill="#fff" stroke="{INK}" stroke-width="1.4"/>')

        if kind == "many0":
            tip = (x + dx * 14, y + dy * 14)
            for k in (-1, 0, 1):
                seg(x + px * 8 * k, y + py * 8 * k, *tip)
            circ(21)
        elif kind == "one":
            bar(7); bar(12)
        elif kind == "one0":
            bar(7); circ(16)

    def table(self, x, y, w, name, rows, head=26, rh=20):
        h = head + rh * len(rows) + 6
        self.rect(x, y, w, h, "#fff", BLUE, 1.4)
        self.el.append(f'<rect x="{x}" y="{y}" width="{w}" height="{head}" fill="{BLUE}" stroke="{BLUE}" stroke-width="1.4"/>')
        self.text(x + 10, y + head - 8, name, 15.5, 700, "start", "#fff")
        for i, (k, c) in enumerate(rows):
            by = y + head + rh * (i + 1) - 4
            if k:
                self.text(x + 10, by, k, 12.5, 700, "start", "#0B4F8A")
            self.text(x + 40, by, c, 14.5, 700 if k == "PK" else 400, "start", INK, underline=(k == "PK"))
        return dict(x=x, y=y, w=w, h=h, r=x + w, b=y + h, cx=x + w / 2)

    def cls(self, x, y, w, name, attrs=(), methods=(), stereo=None, pal="blue", italic=False, ital_methods=(),
            static=()):
        f, s = PAL[pal]
        lh = 19
        head = 44 if stereo else 30
        h = head + (len(attrs) * lh + 8 if attrs else 6) + (len(methods) * lh + 8 if methods else 0)
        self.rect(x, y, w, h, "#fff", s, 1.4)
        self.el.append(f'<rect x="{x}" y="{y}" width="{w}" height="{head}" fill="{f}" stroke="{s}" stroke-width="1.4"/>')
        if stereo:
            self.text(x + w / 2, y + 17, f"«{stereo}»", 13, 400, "middle")
            self.text(x + w / 2, y + 36, name, 15, 700, "middle", italic=italic)
        else:
            self.text(x + w / 2, y + 21, name, 15, 700, "middle", italic=italic)
        cy = y + head
        if attrs:
            for i, a in enumerate(attrs):
                self.text(x + 8, cy + lh * (i + 1), a, 13.5, family=MONO, underline=a in static)
            cy += len(attrs) * lh + 8
            self.el.append(f'<line x1="{x}" y1="{cy}" x2="{x + w}" y2="{cy}" stroke="{s}" stroke-width="1.2"/>')
        for i, m in enumerate(methods):
            self.text(x + 8, cy + lh * (i + 1), m, 13.5, family=MONO, italic=m in ital_methods,
                      underline=m in static)
        return dict(x=x, y=y, w=w, h=h, r=x + w, b=y + h, cx=x + w / 2, cy=y + h / 2)

    def frame(self, x, y, w, h, title, dash=True, fill="none", right=False):
        self.rect(x, y, w, h, fill, "#7F7F7F", 1.3, 6, dash)
        if right:
            self.text(x + w - 10, y + 19, title, 13.5, 700, "end", "#404040", bg=True)
        else:
            self.text(x + 10, y + 19, title, 13.5, 700, "start", "#404040", bg=True)

    def render(self, name):
        defs = f"""<defs>
<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse">
  <path d="M0 0 L10 5 L0 10 z" fill="{INK}"/></marker>
<marker id="open" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse">
  <path d="M0 0 L10 5 L0 10" fill="none" stroke="{INK}" stroke-width="1.5"/></marker>
<marker id="tri" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="13" markerHeight="13" orient="auto-start-reverse">
  <path d="M0 0 L12 6 L0 12 z" fill="#fff" stroke="{INK}" stroke-width="1.3"/></marker>
</defs>"""
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
               f'viewBox="0 0 {self.w} {self.h}">{defs}<rect width="100%" height="100%" fill="#fff"/>'
               + "\n".join(self.el) + "</svg>")
        (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")
        page = f"<html><body style='margin:0;background:#fff'>{svg}</body></html>"
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(device_scale_factor=3, viewport={"width": self.w + 20, "height": self.h + 20})
            pg.set_content(page)
            pg.locator("svg").screenshot(path=str(OUT / f"{name}.png"))
            b.close()
        print("rendered", name, self.w, "x", self.h)


# =============================================================================== Hình 1: ERD
def hinh1():
    s = Svg(840, 828)
    X = [30, 310, 590]
    TW = 225
    W = s.table(X[0], 30, TW, "wallet", [("PK", "id"), ("FK", "user_id"), ("", "name"), ("", "wallet_type"),
                                          ("", "balance"), ("", "currency"), ("", "is_active")])
    T = s.table(X[1], 30, TW, "expense_transaction", [
        ("PK", "id"), ("FK", "user_id"), ("FK", "wallet_id"), ("FK", "category_id"), ("", "transaction_type"),
        ("", "amount"), ("", "transaction_date"), ("", "note"), ("", "is_anomaly"), ("", "anomaly_score")])
    A = s.table(X[2], 30, TW, "budget_alert_log", [
        ("PK", "id"), ("FK", "user_id"), ("FK", "budget_id"), ("FK", "transaction_id"), ("", "alert_type"),
        ("", "message"), ("", "predicted_exhaustion_date"), ("", "is_read")])
    U = s.table(X[1], 300, TW, "user_account", [
        ("PK", "id"), ("UK", "email"), ("UK", "student_code"), ("", "full_name"), ("", "role"),
        ("", "monthly_income_limit"), ("", "dorm_area"), ("", "is_active")])
    B = s.table(X[0], 530, TW, "recurring_bill", [
        ("PK", "id"), ("FK", "user_id"), ("FK", "wallet_id"), ("FK", "category_id"), ("", "title"), ("", "amount"),
        ("", "due_day"), ("", "frequency"), ("", "status"), ("", "auto_deduct"), ("", "last_paid_at"),
        ("", "is_active")])
    C = s.table(X[1], 530, TW, "expense_category", [
        ("PK", "id"), ("FK", "user_id"), ("", "name"), ("", "category_type"), ("", "is_essential"),
        ("", "description")])
    M = s.table(X[2], 530, TW, "monthly_budget", [
        ("PK", "id"), ("FK", "user_id"), ("FK", "category_id"), ("", "month"), ("", "year"),
        ("", "allocated_amount"), ("", "spent_amount"), ("", "alert_threshold_pct")])

    def rel(pts, parent, child):
        s.line(pts)
        (x0, y0), (x1, y1) = pts[0], pts[1]
        n = max(abs(x1 - x0), abs(y1 - y0)) or 1
        s.er_end(x0, y0, (x1 - x0) / n, (y1 - y0) / n, parent)
        (x2, y2), (x3, y3) = pts[-1], pts[-2]
        n = max(abs(x3 - x2), abs(y3 - y2)) or 1
        s.er_end(x2, y2, (x3 - x2) / n, (y3 - y2) / n, child)

    # ring (parent end first)
    rel([(W["r"], 110), (T["x"], 110)], "one", "many0")                      # wallet 1 - n transaction
    rel([(T["r"], 110), (A["x"], 110)], "one0", "many0")                     # transaction 0..1 - n alert
    rel([(M["x"] + 185, M["y"]), (A["x"] + 185, A["b"])], "one0", "many0")   # budget 0..1 - n alert
    rel([(C["r"], 590), (M["x"], 590)], "one0", "many0")                     # category - budget
    rel([(C["x"], 590), (B["r"], 590)], "one0", "many0")                     # category - bill
    rel([(W["x"] + 45, W["b"]), (B["x"] + 45, B["y"])], "one0", "many0")     # wallet - bill
    # category - transaction, routed outside the ring
    rel([(C["cx"], C["b"]), (C["cx"], 812), (12, 812), (12, 12), (T["cx"] + 60, 12), (T["cx"] + 60, T["y"])],
        "one0", "many0")
    # user spokes
    rel([(U["cx"], U["y"]), (U["cx"], T["b"])], "one", "many0")
    rel([(U["cx"], U["b"]), (U["cx"], C["y"])], "one0", "many0")
    rel([(U["x"], 330), (200, 330), (200, W["b"])], "one", "many0")
    rel([(U["x"], 460), (200, 460), (200, B["y"])], "one", "many0")
    rel([(U["r"], 330), (650, 330), (650, A["b"])], "one", "many0")
    rel([(U["r"], 460), (650, 460), (650, M["y"])], "one", "many0")
    s.render("hinh1_erd")


# =============================================================================== Hình 2: function tree
def hinh2():
    s = Svg(840, 566)
    s.box(200, 8, 440, 58, [dict(t="Hệ thống quản lý và phân tích chi tiêu sinh viên", size=15.5, w=700, fill="#fff"),
                            dict(t="22 chức năng · 41 thao tác API", size=14, fill="#fff")],
          fill=BLUE, stroke=BLUE)
    mods = [
        ("M1. Xác thực,", "quản trị", "4 chức năng · 8 API", [
            ("FR-01", "Đăng ký bằng", "email UIT"), ("FR-02", "Đăng nhập, làm", "mới token JWT"),
            ("FR-03", "Hồ sơ, trợ cấp", "tháng, khu KTX"), ("FR-04", "Admin thống kê,", "khóa/mở tài khoản")]),
        ("M2. Ví tiền,", "danh mục", "4 chức năng · 10 API", [
            ("FR-05", "Tạo, xem, cập", "nhật ví tiền"), ("FR-06", "Xóa mềm ví tiền", ""),
            ("FR-07", "Chuyển tiền giữa", "hai ví (atomic)"), ("FR-08", "Danh mục thu chi,", "cờ thiết yếu")]),
        ("M3. Giao dịch,", "hóa đơn định kỳ", "5 chức năng · 9 API", [
            ("FR-09", "Ghi nhận thu chi,", "chấm bất thường"), ("FR-10", "Sửa giao dịch, bù", "trừ số dư ví"),
            ("FR-11", "Xóa mềm giao dịch,", "hoàn tiền về ví"), ("FR-12", "Tra cứu, lọc giao", "dịch đa tiêu chí"),
            ("FR-13", "Hóa đơn KTX,", "thanh toán theo kỳ")]),
        ("M4. Ngân sách,", "cảnh báo", "4 chức năng · 7 API", [
            ("FR-14", "Lập, điều chỉnh", "ngân sách tháng"), ("FR-15", "Sao chép ngân", "sách tháng trước"),
            ("FR-16", "Theo dõi tiến độ,", "cảnh báo 80%/100%"), ("FR-17", "Hộp thư cảnh báo,", "đánh dấu đã đọc")]),
        ("M5. Phân tích,", "dự báo", "5 chức năng · 7 API", [
            ("FR-18", "Dự báo ngày cạn", "ví (Huber)"), ("FR-19", "Phát hiện chi bất", "thường (Z, IQR)"),
            ("FR-20", "Sức khỏe tài chính,", "khuyến nghị, rủi ro"), ("FR-21", "Tỷ trọng chi thiết", "yếu, dashboard"),
            ("FR-22", "Xuất báo cáo", "CSV, Excel")]),
    ]
    cw, gap, x0 = 156, 8, 10
    xs = [x0 + i * (cw + gap) for i in range(5)]
    s.line([(420, 66), (420, 86)])
    s.line([(xs[0] + cw / 2, 86), (xs[-1] + cw / 2, 86)])
    for x, (l1, l2, l3, leaves) in zip(xs, mods):
        s.line([(x + cw / 2, 86), (x + cw / 2, 102)])
        s.box(x, 102, cw, 70, [dict(t=l1, size=14.5, w=700), dict(t=l2, size=14.5, w=700),
                               dict(t=l3, size=13)], pal="blue")
        rail = x + 9
        y = 192
        ys = []
        for code, a, b in leaves:
            hl = code == "FR-09"
            lines = [dict(t=code, size=13.5, w=700)] + [dict(t=t, size=13.5) for t in (a, b) if t]
            s.box(x + 18, y, cw - 18, 64, lines, pal="orange" if hl else "white", align="start")
            ys.append(y + 32)
            y += 72
        s.line([(rail, 172), (rail, ys[-1])])
        for yy in ys:
            s.line([(rail, yy), (x + 18, yy)])
    s.render("hinh2_chuc_nang")


# =============================================================================== Hình 3: layered MVT
def hinh3():
    s = Svg(840, 476)
    s.box(90, 6, 240, 52, [dict(t="Máy khách", size=15.5, w=700),
                            dict(t="Swagger UI · Postman · trình duyệt", size=13.5)], pal="gray")
    s.frame(20, 86, 380, 128, "V – views/, urls.py")
    s.frame(430, 86, 390, 128, "T – serializers/, templates/")
    s.box(40, 114, 340, 84, [dict(t="View (DRF + Django)", size=15.5, w=700),
                             dict(t="urls.py → APIView, TemplateView", size=13.5),
                             dict(t="quyền: IsAdmin, IsStudentOwner", size=13.5),
                             dict(t="lỗi: custom_exception_handler", size=13.5)], pal="blue")
    s.box(450, 112, 350, 42, [dict(t="Serializer", size=15, w=700),
                              dict(t="kiểm tra đầu vào, định dạng JSON", size=13.5)], pal="blue")
    s.box(450, 162, 350, 42, [dict(t="Template", size=15, w=700),
                              dict(t="dashboard.html", size=13.5, f=MONO)], pal="blue")
    s.label(222, 77, "HTTP + JWT", 13.5, anchor="start")
    s.line([(210, 58), (210, 114)], end="arrow")
    s.line([(380, 133), (450, 133)], end="arrow")
    s.line([(380, 183), (450, 183)], end="arrow")

    s.frame(20, 240, 580, 226, "M – models/, repositories/, services/, engines/", right=True)
    s.box(40, 286, 250, 60, [dict(t="Service", size=15.5, w=700), dict(t="nghiệp vụ, @transaction.atomic", size=13.5)],
          pal="orange")
    s.box(330, 274, 250, 84, [dict(t="Engine (Python thuần)", size=15.5, w=700),
                              dict(t="Pandas, scikit-learn,", size=13.5),
                              dict(t="không import Django", size=13.5),
                              dict(t="MLModelRegistry (Singleton)", size=13.5)], pal="orange")
    s.box(40, 380, 250, 70, [dict(t="Repository", size=15.5, w=700),
                             dict(t="select_related, aggregate", size=13.5),
                             dict(t="select_for_update", size=13.5)], pal="orange")
    s.box(330, 380, 250, 70, [dict(t="Model", size=15.5, w=700), dict(t="7 bảng kế thừa BaseModel", size=13.5),
                              dict(t="xóa mềm bằng cờ is_deleted", size=13.5)], pal="blue")
    s.box(630, 380, 190, 70, [dict(t="PostgreSQL 16", size=15.5, w=700),
                              dict(t="SQLite khi chạy dev", size=13.5)], pal="green")
    s.line([(165, 198), (165, 286)], end="arrow")
    s.label(310, 307, "gọi", 13)
    s.line([(290, 316), (330, 316)], end="arrow")
    s.line([(165, 346), (165, 380)], end="arrow")
    s.label(310, 406, "ORM", 13)
    s.line([(290, 415), (330, 415)], end="arrow")
    s.text(614, 406, "SQL", 13, anchor="middle")
    s.line([(580, 415), (630, 415)], end="arrow")
    s.render("hinh3_kien_truc")


# =============================================================================== Hình 4: class diagram, business modules
def hinh4():
    s = Svg(840, 900)
    # views and permissions
    s.box(16, 8, 452, 46, [dict(t="Các lớp View (kế thừa APIView)", size=15, w=700),
                           dict(t="mỗi lớp phục vụ một nhóm API của 5 phân hệ", size=13.5)], pal="blue", rx=0)
    s.box(600, 8, 224, 46, [dict(t="IsAdmin, IsStudentOwner", size=15, w=700),
                            dict(t="kế thừa BasePermission", size=13.5)], pal="yellow", rx=0)
    s.line([(468, 31), (600, 31)], end="open", dash=True)
    s.text(534, 25, "«use»", 13, anchor="middle")

    # services
    X, w = [16, 294, 572], 252
    top = 82
    y1 = top + 28
    wa = s.cls(X[0], y1, w, "WalletService", ["+ wallet_repo, transaction_repo"],
               ["+ create_wallet()", "+ transfer_between_wallets()"], pal="orange")
    tx = s.cls(X[1], y1, w, "TransactionService", ["+ wallet_repo, transaction_repo", "+ budget_repo, budget_service"],
               ["+ record_transaction()", "+ update_transaction()", "+ pay_recurring_bill()"], pal="orange")
    an = s.cls(X[2], y1, w, "AnalyticsService", ["+ wallet_repo, transaction_repo", "+ budget_repo"],
               ["+ forecast_burn_rate()", "+ detect_anomalies()", "+ financial_health()"], pal="orange")
    y2 = tx["b"] + 30
    bu = s.cls(X[1], y2, w, "BudgetService", ["+ budget_repo, transaction_repo", "+ alert_service"],
               ["+ create_budget()", "+ sync_budgets_on_expense()"], pal="orange")
    al = s.cls(X[0], y2, w, "BudgetAlertService", ["+ budget_repo"],
               ["+ evaluate_transition()", "+ mark_alert_as_read()"], pal="orange")
    s.box(X[2], y2 + 20, w, 62, [dict(t="engines/", size=15, w=700),
                                 dict(t="các lớp phân tích (Hình 5)", size=13.5)], pal="teal", rx=0)
    bot = bu["b"] + 12
    s.frame(8, top, 824, bot - top, "services/, engines/")
    s.line([(242, 54), (242, top)], end="open", dash=True)
    s.line([(tx["cx"], tx["b"]), (tx["cx"], bu["y"])], end="open")
    s.line([(bu["x"], y2 + 50), (al["r"], y2 + 50)], end="open")
    s.line([(an["cx"] + 40, an["b"]), (an["cx"] + 40, y2 + 20)], end="open", dash=True)
    s.line([(tx["r"] - 30, tx["b"]), (tx["r"] - 30, tx["b"] + 13), (X[2] + 60, tx["b"] + 13), (X[2] + 60, y2 + 20)],
           end="open", dash=True)

    # repositories
    rtop = bot + 22
    s.line([(420, bot), (420, rtop)], end="open", dash=True)
    base = s.cls(16, rtop + 28, 200, "BaseRepository<T>", [], ["+ get_by_id()", "+ create()", "+ soft_delete()"],
                 pal="teal")
    cx, cw = [248, 442, 636], 188
    ry = rtop + 52
    repos = [s.cls(x, ry, cw, n, [], [m], pal="orange") for x, n, m in zip(
        cx, ["WalletRepository", "TransactionRepository", "BudgetRepository"],
        ["+ get_total_balance()", "+ get_expense_history()", "+ create_alert()"])]
    bus = ry - 11
    for r in repos:
        s.line([(r["cx"], r["y"]), (r["cx"], bus)])
    s.line([(repos[-1]["cx"], bus), (base["r"], bus)], end="tri")
    rbot = base["b"] + 10
    s.frame(8, rtop, 824, rbot - rtop, "repositories/")

    # models
    mtop = rbot + 22
    bm = s.cls(16, mtop + 28, 200, "BaseModel", ["+ id: UUID", "+ is_deleted: bool"],
               ["+ soft_delete()", "+ restore()"], stereo="abstract", pal="teal", italic=True)
    my = mtop + 28
    m1 = [s.cls(x, my, cw, n, pal="blue") for x, n in zip(cx, ["Wallet", "ExpenseTransaction", "MonthlyBudget"])]
    my2 = m1[0]["b"] + 44
    qw = 138
    m2 = [s.cls(248 + i * (qw + 8), my2, qw, n, pal="blue") for i, n in enumerate(
        ["UserAccount", "ExpenseCategory", "RecurringBill", "BudgetAlertLog"])]
    mb = m1[0]["b"] + 22
    for m in m1:
        s.line([(m["cx"], m["b"]), (m["cx"], mb)])
    for m in m2:
        s.line([(m["cx"], m["y"]), (m["cx"], mb)])
    s.line([(m2[-1]["cx"], mb), (bm["r"], mb)], end="tri")
    mbot = bm["b"] + 10
    s.frame(8, mtop, 824, mbot - mtop, "models/")
    for r, m in zip(repos, m1):
        s.line([(r["cx"], r["b"]), (m["cx"], m["y"])], end="open", dash=True)
    s.h = int(mbot + 8)
    s.render("hinh4_so_do_lop_phan_he")


# =============================================================================== Hình 5: class diagram, analytics engines
def hinh5():
    """Only the members that show the three patterns; ModelRegistry (parent of MLModelRegistry) is left out."""
    s = Svg(840, 600)
    abstract = ["+ preprocess(df): DataFrame", "+ has_enough_data(df): bool", "+ insufficient_result(df): TResult",
                "+ compute(df): TResult"]
    base = s.cls(235, 8, 370, "BaseFinancialAnalyzer<TResult>", [],
                 ["+ analyze(records): TResult «final»"] + abstract,
                 stereo="abstract", pal="teal", italic=True, ital_methods=set(abstract))
    subs_y = base["b"] + 44
    w4, g4 = 198, 12
    subs = [s.cls(8 + k * (w4 + g4), subs_y, w4, n, [m], pal="blue") for k, (n, m) in enumerate([
        ("BurnRateForecaster", "- _current_balance"), ("FinancialHealthScorer", "- _income_mtd"),
        ("SpendingAnomalyDetector", "+ evaluate_candidate()"), ("MLRiskClassifier", "- _model_provider")])]
    bus = base["b"] + 24
    s.line([(subs[0]["cx"], bus), (subs[-1]["cx"], bus)])
    for c in subs:
        s.line([(c["cx"], c["y"]), (c["cx"], bus)])
    s.line([(base["cx"], bus), (base["cx"], base["b"])], end="tri")

    row3 = subs[0]["b"] + 52

    def family(x, w, name, method, kids):
        top = s.cls(x, row3, w, name, [], [method], stereo="abstract", pal="orange", italic=True,
                    ital_methods={method})
        y = top["b"] + 28
        for k in kids:
            c = s.cls(x + 36, y, w - 36, k, pal="blue")
            s.line([(c["x"], c["cy"]), (x + 18, c["cy"])])
            y = c["b"] + 10
        s.line([(x + 18, c["cy"]), (x + 18, top["b"])], end="tri")
        return top, c

    ss, s2 = family(8, 284, "SavingStrategy", "+ build_recommendation()",
                    ["BalancedEarlyMonthStrategy", "EmergencyEndOfMonthStrategy"])
    ex, e2 = family(310, 246, "BaseReportExporter", "+ generate(): bytes",
                    ["CSVReportExporter", "ExcelReportExporter"])
    mp = s.cls(574, row3, 258, "ModelProvider", [], ["+ get_model(model_name)"], stereo="protocol", pal="yellow")
    ms = s.cls(574, mp["b"] + 34, 258, "MLModelRegistry", [], ["+ get_instance()"], stereo="singleton",
               pal="yellow", static={"+ get_instance()"})
    s.line([(ms["cx"], ms["y"]), (mp["cx"], mp["b"])], end="tri", dash=True)
    fh, ml = subs[1], subs[3]
    ym = fh["b"] + 24
    s.line([(fh["cx"], fh["b"]), (fh["cx"], ym), (ss["cx"], ym), (ss["cx"], ss["y"])], end="open", dash=True)
    s.text((fh["cx"] + ss["cx"]) / 2, ym - 6, "«use»", 13, anchor="middle")
    s.line([(ml["cx"], ml["b"]), (ml["cx"], mp["y"])], end="open", dash=True)
    s.text(ml["cx"] + 8, ym + 4, "«use»", 13)
    s.h = int(max(s2["b"], e2["b"], ms["b"]) + 10)
    s.render("hinh5_so_do_lop_phan_tich")


# =============================================================================== Hình 6: sequence
def hinh6():
    parts = [("Client", "", 53, 88), ("View", "+ Serializer", 190, 112), ("Transaction", "Service", 366, 130),
             ("Repository", "+ CSDL", 512, 122), ("SpendingAnomaly", "Detector", 644, 130),
             ("BudgetService", "+ AlertService", 773, 116)]
    xs = [p[2] for p in parts]
    y = 72
    ev = []

    def msg(a, b, lab, ret=False, gap=27):
        nonlocal y
        y += gap
        ev.append((a, b, lab, ret, y))

    msg(0, 1, "POST /transactions/")
    msg(1, 2, "record_transaction()")
    atomic_top = y + 14
    y += 24
    msg(2, 3, "khóa ví FOR UPDATE")
    alt_top = y + 14
    y += 22
    msg(2, 1, "InsufficientBalanceException", True)
    msg(1, 0, "HTTP 400", True)
    alt_mid = y + 14
    y += 18
    msg(2, 4, "evaluate_candidate()")
    msg(4, 2, "is_anomaly, anomaly_score", True)
    msg(2, 3, "lưu số dư, giao dịch")
    msg(2, 5, "sync_budgets_on_expense()")
    msg(5, 3, "tính lại số đã chi, tạo cảnh báo")
    msg(2, 3, "[bất thường] cảnh báo")
    alt_bot = y + 14
    atomic_bot = alt_bot + 10
    y = atomic_bot
    msg(2, 1, "giao dịch đã lưu", True)
    msg(1, 0, "HTTP 201 + JSON", True)
    s = Svg(840, y + 18)
    for a, b, x, w in parts:
        s.box(x - w / 2, 8, w, 50, [dict(t=a, size=14, w=700)] + ([dict(t=b, size=13)] if b else []), pal="blue")
        s.line([(x, 58), (x, s.h - 6)], dash=True, sw=1.1, color="#7F7F7F")
    s.frame(4, atomic_top, 832, atomic_bot - atomic_top, "critical: @transaction.atomic", dash=False)
    s.frame(14, alt_top, 812, alt_bot - alt_top, "alt  [không đủ số dư]", dash=False)
    s.line([(14, alt_mid), (826, alt_mid)], dash=True, sw=1.1)
    s.text(24, alt_mid + 19, "[đủ số dư]", 13.5, 700, fill="#404040", bg=True)
    # labels first, so that their white background never covers an arrow
    for a, b, lab, ret, yy in ev:
        s.label((xs[a] + xs[b]) / 2, yy - 8, lab, 13.5)
    for a, b, lab, ret, yy in ev:
        s.line([(xs[a], yy), (xs[b], yy)], end="open" if ret else "arrow", dash=ret)
    s.render("hinh6_tuan_tu_giao_dich")


# =============================================================================== Hình 7: deployment
def hinh7():
    s = Svg(840, 236)
    s.box(8, 34, 192, 76, [dict(t="Máy khách", size=15.5, w=700), dict(t="trình duyệt, Postman", size=13.5)],
          pal="gray")
    s.box(8, 136, 192, 76, [dict(t="Tệp mô hình ML", size=15.5, w=700),
                            dict(t="risk_rf_berka.joblib", size=13.5), dict(t="+ manifest (sha256)", size=13.5)],
          pal="yellow")
    s.frame(292, 6, 540, 222, "docker compose")
    s.box(308, 34, 254, 178, [dict(t="Container web", size=15.5, w=700), dict(t="Django 5 + DRF", size=13.5),
                              dict(t="chờ db sẵn sàng (pg_isready)", size=13.5),
                              dict(t="migrate → seed_data", size=13.5), dict(t="→ runserver", size=13.5)], pal="blue")
    s.box(646, 34, 170, 178, [dict(t="Container db", size=15.5, w=700), dict(t="PostgreSQL 16", size=13.5),
                              dict(t="dữ liệu trong volume", size=13.5), dict(t="cổng máy: 5433", size=13.5)],
          pal="green")
    s.text(246, 64, "HTTP :8000", 13.5, anchor="middle")
    s.line([(200, 72), (308, 72)], end="arrow")
    s.text(246, 166, "joblib.load", 13.5, anchor="middle")
    s.line([(200, 174), (308, 174)], end="arrow")
    s.text(604, 115, "TCP 5432", 13.5, anchor="middle")
    s.line([(562, 123), (646, 123)], end="arrow")
    s.render("hinh7_trien_khai")


if __name__ == "__main__":
    only = set(sys.argv[2:])
    for fn in (hinh1, hinh2, hinh3, hinh4, hinh5, hinh6, hinh7):
        if not only or fn.__name__ in only:
            fn()
