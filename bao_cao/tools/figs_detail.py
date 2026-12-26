"""Detailed design figures (Hình 12-24) for the report's design appendix, same style as figs_v2.py.

Usage: python figs_detail.py <out_dir> [hinh12 hinh13 ...]
"""
import sys

from figs_v2 import INK, Svg

X3, W3 = [8, 288, 568], 264


# =============================================================================== helpers
def down(s, a, b, dx=0, dash=True, end="open"):
    """Straight vertical connector from box a (bottom) to box b (top)."""
    s.line([(b["cx"] + dx, a["b"]), (b["cx"] + dx, b["y"])], end=end, dash=dash)


def inherit_h(s, child, parent, y=None):
    y = y or parent["y"] + 15
    if child["x"] < parent["x"]:
        s.line([(child["r"], y), (parent["x"], y)], end="tri")
    else:
        s.line([(child["x"], y), (parent["r"], y)], end="tri")


def ellipse(s, cx, cy, text, rx=122, ry=21, pal=("#DAE8FC", "#6C8EBF")):
    s.el.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="{pal[0]}" stroke="{pal[1]}" stroke-width="1.4"/>')
    s.text(cx, cy + 5, text, 14, anchor="middle")


def actor(s, cx, cy, name):
    s.el.append(f'<circle cx="{cx}" cy="{cy - 34}" r="11" fill="#fff" stroke="{INK}" stroke-width="1.6"/>')
    for a, b, c, d in ((0, -23, 0, 8), (-18, -12, 18, -12), (0, 8, -15, 30), (0, 8, 15, 30)):
        s.el.append(f'<line x1="{cx + a}" y1="{cy + b}" x2="{cx + c}" y2="{cy + d}" stroke="{INK}" stroke-width="1.6"/>')
    s.text(cx, cy + 50, name, 15, 700, "middle")


def diamond(s, cx, cy, w, h, lines):
    pts = f"{cx},{cy - h / 2} {cx + w / 2},{cy} {cx},{cy + h / 2} {cx - w / 2},{cy}"
    s.el.append(f'<polygon points="{pts}" fill="#FFF2CC" stroke="#D6B656" stroke-width="1.4"/>')
    y = cy - (len(lines) - 1) * 9 + 5
    for ln in lines:
        s.text(cx, y, ln, 13.5, anchor="middle")
        y += 18


def step(s, cx, cy, w, h, lines, pal="blue", rx=4):
    s.box(cx - w / 2, cy - h / 2, w, h, [dict(t=t, size=13.5, w=700 if t.startswith("*") else 400) if not t.startswith("*")
                                       else dict(t=t[1:], size=13.5, w=700) for t in lines], pal=pal, rx=rx)


def seq(name, parts, script, gap=30):
    """parts: (title, subtitle, x, width). script: tuples msg/ret/self/open/else/close."""
    xs = [p[2] for p in parts]
    y, ev, frames, stack = 66, [], [], []
    for it in script:
        k = it[0]
        if k in ("msg", "ret"):
            y += gap
            ev.append((k, it[1], it[2], it[3], y))
        elif k == "self":
            y += gap
            ev.append((k, it[1], it[1], it[2], y))
            y += 12
        elif k == "open":
            y += 14
            stack.append([it[1], y, [], len(stack)])
            y += 16
        elif k == "else":
            y += 14
            stack[-1][2].append((it[1], y))
            y += 14
        elif k == "close":
            y += 14
            t, top, elses, lv = stack.pop()
            frames.append((t, top, y, elses, lv))
    s = Svg(840, y + 22)
    for a, b, x, w in parts:
        s.box(x - w / 2, 8, w, 48, [dict(t=a, size=14, w=700)] + ([dict(t=b, size=13)] if b else []), pal="blue")
        s.line([(x, 56), (x, s.h - 6)], dash=True, sw=1.1, color="#7F7F7F")
    for t, top, bot, elses, lv in sorted(frames, key=lambda f: f[4]):
        m = 4 + 9 * lv
        s.frame(m, top, 840 - 2 * m, bot - top, t, dash=False)
        for et, ey in elses:
            s.line([(m, ey), (840 - m, ey)], dash=True, sw=1.1)
            s.text(m + 10, ey + 18, et, 13.5, 700, fill="#404040", bg=True)
    for k, a, b, lab, yy in ev:
        if k == "self":
            s.label(xs[a] + 34, yy + 8, lab, 13.5, anchor="start")
        else:
            s.label((xs[a] + xs[b]) / 2, yy - 8, lab, 13.5)
    for k, a, b, lab, yy in ev:
        if k == "self":
            s.line([(xs[a], yy - 4), (xs[a] + 26, yy - 4), (xs[a] + 26, yy + 12), (xs[a], yy + 12)], end="arrow")
        else:
            s.line([(xs[a], yy), (xs[b], yy)], end="open" if k == "ret" else "arrow", dash=k == "ret")
    s.render(name)


# =============================================================================== Hình 12: use case
def hinh12():
    s = Svg(840, 768)
    s.rect(120, 8, 596, 752, "none", "#7F7F7F", 1.4)
    s.text(418, 30, "Hệ thống quản lý và phân tích chi tiêu sinh viên", 14.5, 700, "middle")
    left = ["Đăng ký tài khoản", "Đăng nhập, làm mới token", "Cập nhật hồ sơ, trợ cấp", "Quản lý ví",
            "Chuyển tiền giữa hai ví", "Quản lý danh mục", "Thanh toán hóa đơn định kỳ", "Ghi nhận thu, chi",
            "Tra cứu, sửa, xóa giao dịch", "Lập, sao chép ngân sách", "Đọc hộp thư cảnh báo",
            "Xem phân tích, dự báo", "Xuất báo cáo CSV, Excel"]
    cx1, cx2 = 268, 578
    ys = [66 + i * 53 + (28 if i > 6 else 0) for i in range(len(left))]
    ax, ay = 50, 386
    for y in ys:
        s.line([(ax + 36, ay - 6), (cx1 - 122, y)], sw=1.1)
    actor(s, ax, ay, "Sinh viên")
    s.line([(790 - 24, ys[1]), (cx1 + 122, ys[1])], sw=1.1)
    for i in (0, 2):
        s.line([(790 - 24, ys[1]), (cx2 + 118, ys[i])], sw=1.1)
    actor(s, 790, ys[1] + 6, "Quản trị viên")
    for y, t in zip(ys, left):
        ellipse(s, cx1, y, t)
    ellipse(s, cx2, ys[0], "Xem thống kê hệ thống", 118)
    ellipse(s, cx2, ys[2], "Khóa, mở tài khoản", 118)
    org = ("#FFE6CC", "#D79B00")
    ellipse(s, cx2, ys[6], "Phát hiện chi bất thường", 118, pal=org)
    ellipse(s, cx2, ys[8], "Cập nhật ngân sách tháng", 118, pal=org)
    ellipse(s, cx2 + 10, ys[10], "Sinh cảnh báo", 92, pal=org)
    # include
    s.line([(cx1, ys[6] + 21), (cx1, ys[7] - 21)], end="open", dash=True)
    s.text(cx1 + 8, (ys[6] + ys[7]) / 2 + 5, "«include»", 13)
    s.line([(cx1 + 116, ys[7] - 7), (cx2 - 112, ys[6] + 8)], end="open", dash=True)
    s.text(392, ys[6] + 22, "«include»", 13)
    s.line([(cx1 + 116, ys[7] + 7), (cx2 - 112, ys[8] - 8)], end="open", dash=True)
    s.text(392, ys[8] - 4, "«include»", 13)
    # extend
    s.line([(cx2 + 6, ys[10] - 21), (cx2 + 6, ys[8] + 21)], end="open", dash=True)
    s.text(cx2 + 14, ys[9] + 5, "«extend»", 13)
    s.line([(cx2 + 100, ys[10] - 6), (704, ys[10] - 6), (704, ys[6]), (cx2 + 118, ys[6])], end="open", dash=True)
    s.text(698, ys[7] + 5, "«extend»", 13, anchor="end")
    s.render("hinh12_use_case")


# =============================================================================== Hình 13: M1
def hinh13():
    s = Svg(840, 900)
    v = [s.cls(X3[0], 8, W3, "StudentRegistrationAPIView", ["permission: AllowAny"], ["+ post(request)"], pal="blue"),
         s.cls(X3[1], 8, W3, "UserProfileAPIView", ["permission: IsAuthenticated"],
               ["+ get(request)", "+ patch(request)"], pal="blue"),
         s.cls(X3[2], 8, W3, "UserAllowanceUpdateAPIView", ["permission: IsAuthenticated"], ["+ patch(request)"], pal="blue")]
    y = v[1]["b"] + 30
    z = [s.cls(X3[0], y, W3, "StudentRegistrationSerializer", [],
               ["+ validate_student_code()", "+ check_identity(attrs)", "+ validate(attrs)", "+ create(data)"], pal="yellow",
               static={"+ check_identity(attrs)"}),
         s.cls(X3[1], y, W3, "UserProfileSerializer", ["fields: 9 (6 chỉ đọc)"], [], pal="yellow"),
         s.cls(X3[2], y, W3, "UserAllowanceUpdateSerializer", ["monthly_income_limit", "dorm_area", "full_name"], [],
               pal="yellow")]
    for a, b in zip(v, z):
        down(s, a, b)
    bus = z[0]["b"] + 20
    yc = bus + 24
    u = s.cls(X3[1], yc, W3, "UserAccount",
              ["+ email: str  {unique}", "+ student_code: str {unique}", "+ full_name: str", "+ role: ADMIN | STUDENT",
               "+ monthly_income_limit", "+ dorm_area: str", "+ is_active: bool", "+ is_staff: bool"],
              ["+ set_password()", "+ check_password()", "+ soft_delete()"], pal="blue")
    s.line([(z[0]["cx"], z[0]["b"]), (z[0]["cx"], bus), (z[2]["cx"], bus), (z[2]["cx"], z[2]["b"])], dash=True)
    s.line([(u["cx"], z[1]["b"]), (u["cx"], u["y"])], end="open", dash=True)
    m = s.cls(X3[0], yc, 214, "UserAccountManager", [], ["+ get_queryset()", "+ create_user()", "+ create_superuser()"],
              pal="teal")
    s.line([(u["x"], yc + 50), (m["r"], yc + 50)], end="open")
    s.text((u["x"] + m["r"]) / 2, yc + 44, "objects", 13, anchor="middle")
    t = s.cls(X3[0], m["b"] + 34, 244, "TokenObtainPairView", ["TokenRefreshView (SimpleJWT)"], ["+ post(request)"], pal="gray")
    s.line([(t["r"], t["cy"]), (u["x"], t["cy"])], end="open", dash=True)
    # parents
    px, pw = 604, 228
    b = s.cls(px, yc, pw, "BaseModel", ["+ id: UUID", "+ created_at, updated_at", "+ is_deleted: bool"], [], stereo="abstract",
              pal="teal", italic=True)
    a = s.cls(px, b["b"] + 16, pw, "AbstractBaseUser", ["+ password, last_login"], [], pal="gray", italic=True)
    p = s.cls(px, a["b"] + 16, pw, "PermissionsMixin", ["+ is_superuser"], [], pal="gray", italic=True)
    for q in (b, a, p):
        s.line([(u["r"], q["cy"]), (q["x"], q["cy"])], end="tri")
    # admin
    ya = max(u["b"], p["b"]) + 46
    ia = s.cls(X3[0], ya, 236, "IsAdmin", [], ["+ has_permission()"], pal="yellow")
    l = s.cls(X3[1], ya, W3, "AdminUserManagementAPIView", ["permission: IsAdmin"], ["+ get(request)"], pal="blue")
    g = s.cls(X3[2], ya, W3, "AdminUserToggleStatusAPIView", ["permission: IsAdmin"], ["+ patch(request, user_id)"], pal="blue")
    s.line([(l["cx"], l["y"]), (u["cx"], u["b"])], end="open", dash=True)
    s.line([(g["cx"], g["y"]), (g["cx"], ya - 18), (u["cx"] + 70, ya - 18), (u["cx"] + 70, u["b"])], end="open", dash=True)
    s.line([(l["x"], ya + 45), (ia["r"], ya + 45)], end="open", dash=True)
    s.line([(g["cx"], g["b"]), (g["cx"], g["b"] + 18), (ia["cx"], g["b"] + 18), (ia["cx"], ia["b"])], end="open", dash=True)
    s.h = int(g["b"] + 28)
    s.render("hinh13_lop_xac_thuc")


# =============================================================================== Hình 14: M2
def hinh14():
    s = Svg(840, 1100)
    v = [s.cls(X3[0], 8, W3, "WalletListCreateAPIView", [], ["+ get(request)", "+ post(request)"], pal="blue"),
         s.cls(X3[1], 8, W3, "WalletDetailAPIView", [], ["+ get()", "+ put()", "+ delete()"], pal="blue"),
         s.cls(X3[2], 8, W3, "WalletTransferAPIView", [], ["+ post(request)"], pal="blue")]
    y = v[1]["b"] + 46
    sv = s.cls(X3[1], y, W3, "WalletService", ["+ wallet_repo", "+ transaction_repo"],
               ["+ list_user_wallets()", "+ get_wallet_detail()", "+ create_wallet()", "+ update_wallet()", "+ delete_wallet()",
                "+ transfer_between_wallets()"], pal="orange")
    s1 = s.cls(X3[0], y, W3, "WalletSerializer", ["name, wallet_type, balance", "currency, is_active"], [], pal="yellow")
    s2 = s.cls(X3[2], y, W3, "WalletTransferSerializer", ["source_wallet_id: UUID", "target_wallet_id: UUID",
                                                          "amount: Decimal (> 0)", "note: str"], [], pal="yellow")
    s.line([(s1["cx"] - 50, v[0]["b"]), (s1["cx"] - 50, y)], end="open", dash=True)
    s.line([(s2["cx"] + 50, v[2]["b"]), (s2["cx"] + 50, y)], end="open", dash=True)
    bus = y - 22
    s.line([(v[0]["cx"] + 50, v[0]["b"]), (v[0]["cx"] + 50, bus), (v[2]["cx"] - 50, bus), (v[2]["cx"] - 50, v[2]["b"])])
    s.line([(sv["cx"], v[1]["b"]), (sv["cx"], y)], end="open")
    yr = sv["b"] + 40
    r1 = s.cls(X3[0], yr, W3 - 14, "WalletRepository", [], ["+ get_user_wallets()", "+ get_user_wallet_by_id(", "      for_update=False)",
                                                       "+ get_total_balance()"], pal="orange")
    r2 = s.cls(X3[2] + 14, yr, W3 - 14, "TransactionRepository", [], ["+ create()  «kế thừa»"], pal="orange")
    br = s.cls(X3[1] + 24, yr, W3 - 48, "BaseRepository<T>", [], ["+ get_by_id()", "+ create()", "+ update()", "+ soft_delete()"],
               pal="teal")
    by = yr - 18
    s.line([(sv["cx"] - 60, sv["b"]), (sv["cx"] - 60, by), (r1["cx"], by), (r1["cx"], yr)], end="open")
    s.line([(sv["cx"] + 60, sv["b"]), (sv["cx"] + 60, by), (r2["cx"], by), (r2["cx"], yr)], end="open")
    inherit_h(s, r1, br, yr + 44)
    inherit_h(s, r2, br, yr + 44)
    ym = max(r1["b"], br["b"]) + 34
    m1 = s.cls(X3[0], ym, W3 - 14, "Wallet", ["+ user: UserAccount", "+ name: str", "+ wallet_type: str", "+ balance: Decimal (≥ 0)",
                                         "+ currency: str", "+ is_active: bool"], [], pal="blue")
    m2 = s.cls(X3[2] + 14, ym, W3 - 14, "ExpenseTransaction", ["+ wallet: Wallet", "+ transaction_type: TRANSFER", "+ amount: Decimal"],
               [], pal="blue")
    bm = s.cls(X3[1] + 24, ym, W3 - 48, "BaseModel", ["+ id, is_deleted"], ["+ soft_delete()", "+ restore()"], stereo="abstract",
               pal="teal", italic=True)
    down(s, r1, m1)
    down(s, r2, m2)
    inherit_h(s, m1, bm, ym + 66)
    inherit_h(s, m2, bm, ym + 66)
    # categories
    yc = m1["b"] + 26
    y0 = yc + 32
    c1 = s.cls(20, y0, 256, "CategoryListCreateAPIView", [], ["+ get(request)", "+ post(request)"], pal="blue")
    c2 = s.cls(310, y0, 220, "CategoryDetailAPIView", [], ["+ put()", "+ delete()"], pal="blue")
    c3 = s.cls(570, y0, 250, "ExpenseCategory", ["+ user: UserAccount | null", "+ name, description", "+ category_type",
                                                 "+ is_essential: bool"], [], pal="blue")
    yy = max(c1["b"], c3["b"]) + 36
    c4 = s.cls(20, yy, 256, "BudgetRepository", [], ["+ get_available_categories()"], pal="orange")
    c5 = s.cls(310, yy, 220, "ExpenseCategorySerializer", ["fields: 6"], [], pal="yellow")
    s.line([(c4["cx"] - 40, c1["b"]), (c4["cx"] - 40, yy)], end="open")
    s.line([(c1["cx"] + 60, c1["b"]), (c1["cx"] + 60, yy - 16), (c5["cx"] - 50, yy - 16), (c5["cx"] - 50, yy)], end="open", dash=True)
    s.line([(c5["cx"] + 20, c2["b"]), (c5["cx"] + 20, yy)], end="open", dash=True)
    s.line([(c2["r"], y0 + 50), (c3["x"], y0 + 50)], end="open", dash=True)
    s.line([(c5["r"], c5["cy"]), (c3["cx"], c5["cy"]), (c3["cx"], c3["b"])], end="open", dash=True)
    bot = max(c4["b"], c5["b"]) + 12
    s.frame(8, yc, 824, bot - yc, "Danh mục: View làm việc trực tiếp với serializer và model")
    s.h = int(bot + 8)
    s.render("hinh14_lop_vi_danh_muc")


# =============================================================================== Hình 15: M3
def hinh15():
    s = Svg(840, 1100)
    v = [s.cls(X3[0], 8, W3, "TransactionListCreateAPIView", [], ["+ get(request)", "+ post(request)"], pal="blue"),
         s.cls(X3[1], 8, W3, "TransactionDetailAPIView", [], ["+ put(request, id)", "+ delete(request, id)"], pal="blue"),
         s.cls(X3[2], 8, W3, "RecurringBillPayAPIView", [], ["+ post(request, bill_id)"], pal="blue")]
    y = v[0]["b"] + 46
    sv = s.cls(X3[1], y, W3, "TransactionService", ["+ transaction_repo", "+ wallet_repo", "+ budget_repo", "+ budget_service"],
               ["+ list_user_transactions()", "+ record_transaction()", "+ update_transaction()", "+ delete_transaction()",
                "+ pay_recurring_bill()"], pal="orange")
    z = s.cls(X3[0], y, 240, "ExpenseTransactionSerializer", ["wallet, category, amount", "transaction_type, note", "transaction_date",
                                                              "is_anomaly  {chỉ đọc}", "anomaly_score {chỉ đọc}"], ["+ validate_category()"], pal="yellow")
    s.line([(z["cx"] - 40, v[0]["b"]), (z["cx"] - 40, y)], end="open", dash=True)
    f = s.cls(X3[0], z["b"] + 14, 240, "TransactionFilterSerializer", ["ví, danh mục, loại, từ khóa", "khoảng ngày, khoảng tiền"],
              [], pal="yellow")
    s.line([(256, v[0]["b"]), (256, f["cy"]), (f["r"], f["cy"])], end="open", dash=True)
    bus = y - 22
    s.line([(267, v[0]["b"]), (267, bus), (v[2]["cx"], bus), (v[2]["cx"], v[2]["b"])])
    s.line([(sv["cx"], v[1]["b"]), (sv["cx"], y)], end="open")
    d = s.cls(592, y, 240, "SpendingAnomalyDetector", [], ["+ evaluate_candidate()"], pal="teal")
    b = s.cls(592, y + 100, 240, "BudgetService", [], ["+ sync_budgets_on_expense()", "+ recalculate_period_", "      budgets()"], pal="orange")
    s.line([(sv["r"], y + 40), (592, y + 40)], end="open", dash=True)
    s.line([(sv["r"], y + 150), (592, y + 150)], end="open")
    yr = max(sv["b"], f["b"]) + 42
    rs = [s.cls(X3[0], yr, W3, "TransactionRepository", [], ["+ get_user_transactions()", "+ get_user_transaction_", "      for_update()",
                                                             "+ get_expense_history()"], pal="orange"),
          s.cls(X3[1], yr, W3, "WalletRepository", [], ["+ get_user_wallet_by_id(", "      for_update=True)"], pal="orange"),
          s.cls(X3[2], yr, W3, "BudgetRepository", [], ["+ get_fixed_category_ids()", "+ get_active_recurring_bills()", "+ create_alert()"],
                pal="orange")]
    by = yr - 20
    s.line([(sv["cx"], sv["b"]), (sv["cx"], yr)], end="open")
    s.line([(sv["cx"], by), (rs[0]["cx"], by), (rs[0]["cx"], yr)], end="open")
    s.line([(sv["cx"], by), (rs[2]["cx"], by), (rs[2]["cx"], yr)], end="open")
    ym = rs[0]["b"] + 34
    m = [s.cls(X3[0], ym, W3, "ExpenseTransaction", ["+ user, wallet, category", "+ transaction_type", "+ amount: Decimal (> 0)",
                                                     "+ transaction_date", "+ note: str", "+ is_anomaly: bool", "+ anomaly_score: float"], [], pal="blue"),
         s.cls(X3[1] + 24, ym, W3 - 48, "Wallet", ["+ balance: Decimal"], [], pal="blue"),
         s.cls(X3[2], ym, W3, "RecurringBill", ["+ user, wallet, category", "+ title, amount", "+ due_day: 1..31", "+ frequency: str",
                                                "+ status: str", "+ last_paid_at: datetime", "+ auto_deduct, is_active"], [], pal="blue")]
    for a, c in zip(rs, m):
        down(s, a, c)
    s.line([(m[0]["r"], ym + 44), (m[1]["x"], ym + 44)], end="open")
    s.line([(m[2]["x"], ym + 44), (m[1]["r"], ym + 44)], end="open")
    ye = m[2]["b"] + 40
    e1 = s.cls(X3[0], ye, W3, "RecurringBillListCreateAPIView", [], ["+ get(request)", "+ post(request)"], pal="blue")
    e2 = s.cls(X3[1], ye, W3 - 8, "RecurringBillDetailAPIView", [], ["+ put(request, bill_id)", "+ delete(request, bill_id)"], pal="blue")
    e3 = s.cls(X3[2], ye, W3, "RecurringBillSerializer", [], ["+ validate_wallet()", "+ validate_category()"], pal="yellow")
    s.line([(e3["cx"], e3["y"]), (e3["cx"], m[2]["b"])], end="open", dash=True)
    s.line([(e2["r"], e2["cy"]), (e3["x"], e2["cy"])], end="open", dash=True)
    s.line([(e1["cx"], e1["b"]), (e1["cx"], e1["b"] + 18), (e3["cx"], e1["b"] + 18), (e3["cx"], e3["b"])], end="open", dash=True)
    s.h = int(e1["b"] + 28)
    s.render("hinh15_lop_giao_dich")


# =============================================================================== Hình 16: M4
def hinh16():
    s = Svg(840, 1100)
    v = [s.cls(X3[0], 8, 256, "BudgetListCreateAPIView", [], ["+ get(request)", "+ post(request)"], pal="blue"),
         s.cls(276, 8, 256, "BudgetDetailAPIView", [], ["+ put(request, budget_id)", "+ delete(request, budget_id)"], pal="blue"),
         s.cls(544, 8, 288, "BudgetClonePreviousMonthAPIView", [], ["+ post(request)"], pal="blue")]
    y = v[0]["b"] + 56
    sv = s.cls(276, y, 256, "BudgetService", ["+ budget_repo", "+ transaction_repo", "+ alert_service"],
               ["+ list_user_budgets()", "+ create_budget()", "+ update_budget_by_id()", "+ delete_budget_by_id()",
                "+ clone_previous_month_", "      budgets()", "+ sync_budgets_on_expense()", "+ recalculate_period_", "      budgets()",
                "- _calculate_spent()", "- _sync_budget()"], pal="orange")
    z1 = s.cls(8, y, 236, "MonthlyBudgetSerializer", [], ["+ validate_category()"], pal="yellow")
    z2 = s.cls(8, z1["b"] + 16, 236, "MonthlyBudgetUpdateSerializer", ["allocated_amount", "alert_threshold_pct"], [], pal="yellow")
    z3 = s.cls(8, z2["b"] + 16, 236, "BudgetPeriodSerializer", ["month, year, category"], [], pal="yellow")
    s.frame(2, y - 26, 248, z3["b"] - y + 36, "")
    s.text(12, z3["b"] + 26, "serializers/", 13.5, 700, fill="#404040")
    bus = y - 36
    s.line([(v[0]["cx"] + 40, v[0]["b"]), (v[0]["cx"] + 40, bus), (v[2]["cx"], bus), (v[2]["cx"], v[2]["b"])])
    s.line([(sv["cx"], v[1]["b"]), (sv["cx"], y)], end="open")
    s.line([(z1["cx"] - 40, v[0]["b"]), (z1["cx"] - 40, y - 26)], end="open", dash=True)
    al = s.cls(576, y, 256, "BudgetAlertService", ["+ budget_repo"], ["+ usage_pct(spent, allocated)", "+ evaluate_transition()",
                                                                      "+ list_user_alerts()", "+ mark_alert_as_read()"], pal="orange",
               static={"+ usage_pct(spent, allocated)"})
    s.line([(sv["r"], y + 60), (al["x"], y + 60)], end="open")
    a1 = s.cls(576, al["b"] + 44, 236, "BudgetAlertListAPIView", [], ["+ get(request)"], pal="blue")
    a2 = s.cls(576, a1["b"] + 14, 236, "BudgetAlertMarkReadAPIView", [], ["+ patch(request, alert_id)"], pal="blue")
    s.line([(a1["cx"] + 30, a1["y"]), (a1["cx"] + 30, al["b"])], end="open")
    s.line([(a2["r"], a2["cy"]), (824, a2["cy"]), (824, al["b"])], end="open")
    yr = sv["b"] + 44
    r2 = s.cls(276, yr, 256, "BudgetRepository", [], ["+ find_period_budget()", "+ get_user_budgets()", "+ find_matching_budgets()",
                                                      "+ get_period_budgets_for_", "      update()", "+ create_alert()", "+ get_user_alerts()",
                                                      "+ create_anomaly_alert_if_", "      absent()"], pal="orange")
    r1 = s.cls(8, yr, 236, "TransactionRepository", [], ["+ get_monthly_expense_sum()"], pal="orange")
    s.line([(sv["cx"], sv["b"]), (sv["cx"], yr)], end="open")
    s.line([(sv["cx"], yr - 20), (r1["cx"], yr - 20), (r1["cx"], yr)], end="open")
    s.line([(al["x"] + 26, al["b"]), (al["x"] + 26, al["b"] + 22), (554, al["b"] + 22), (554, yr + 40), (r2["r"], yr + 40)], end="open")
    az = s.cls(576, a2["b"] + 40, 256, "BudgetAlertLogSerializer", ["fields: 8, chỉ ghi is_read"], [], pal="yellow")
    s.line([(a2["cx"], a2["b"]), (a2["cx"], az["y"])], end="open", dash=True)
    ym = r2["b"] + 38
    m1 = s.cls(276, ym, 256, "MonthlyBudget", ["+ user, category", "+ month, year", "+ allocated_amount (> 0)", "+ spent_amount (≥ 0)",
                                               "+ alert_threshold_pct"], ["+ usage_percentage", "+ remaining_amount"], pal="blue")
    m2 = s.cls(576, ym, 256, "BudgetAlertLog", ["+ user, budget, transaction", "+ alert_type: str", "+ message: str",
                                                "+ predicted_exhaustion_date", "+ is_read: bool"], [], pal="blue")
    m0 = s.cls(8, ym, 236, "ExpenseTransaction", ["+ amount, transaction_date", "+ category"], [], pal="blue")
    down(s, r1, m0)
    down(s, r2, m1)
    s.line([(r2["r"] - 40, r2["b"]), (r2["r"] - 40, ym - 18), (m2["cx"], ym - 18), (m2["cx"], ym)], end="open", dash=True)
    s.line([(m1["r"], ym + 60), (m2["x"], ym + 60)])
    s.text(m1["r"] + 5, ym + 54, "0..1", 12.5)
    s.text(m2["x"] - 5, ym + 76, "n", 12.5, anchor="end")
    s.h = int(max(m1["b"], m2["b"]) + 10)
    s.render("hinh16_lop_ngan_sach")


# =============================================================================== Hình 17: M5
def hinh17():
    s = Svg(840, 1100)
    s.box(8, 8, 824, 92, [dict(t="Các lớp View của phân hệ phân tích (permission: IsStudentOwner)", size=14.5, w=700),
                          dict(t="BurnRateForecastAPIView · AnomalyDetectionAPIView · AnomalyScanAPIView", size=13.5),
                          dict(t="FinancialHealthScoreAPIView · MLRiskAPIView · SpendingStructureAPIView", size=13.5),
                          dict(t="ReportExportAPIView", size=13.5)], pal="blue", rx=0)
    y = 132
    sv = s.cls(276, y, 280, "AnalyticsService", ["+ transaction_repo", "+ wallet_repo", "+ budget_repo", "+ model_provider"],
               ["+ forecast_burn_rate()", "+ detect_anomalies()", "+ scan_anomalies()", "+ financial_health()", "+ ml_risk()",
                "+ spending_structure()", "+ build_export()"], pal="orange")
    s.line([(sv["cx"], 100), (sv["cx"], y)], end="open")
    r1 = s.cls(8, y, 236, "TransactionRepository", [], ["+ get_expense_history()", "+ get_cashflow_history()", "+ get_monthly_income_sum()",
                                                        "+ bulk_update_anomaly_flags()"], pal="orange")
    r2 = s.cls(8, r1["b"] + 12, 236, "WalletRepository", [], ["+ get_total_balance()"], pal="orange")
    r3 = s.cls(8, r2["b"] + 12, 236, "BudgetRepository", [], ["+ get_fixed_category_ids()", "+ get_pending_fixed_bills_", "      total()",
                                                              "+ get_month_budget_limit()"], pal="orange")
    for r in (r1, r2, r3):
        yy = min(r["cy"], sv["b"] - 10)
        s.line([(sv["x"], yy), (r["r"], yy)], end="open")
    mp = s.cls(590, y, 242, "ModelProvider", [], ["+ get_model(model_name)"], stereo="protocol", pal="yellow")
    mr = s.cls(590, mp["b"] + 32, 242, "MLModelRegistry", [], ["+ get_instance()"], stereo="singleton", pal="yellow",
               static={"+ get_instance()"})
    s.line([(mr["cx"], mr["y"]), (mp["cx"], mp["b"])], end="tri", dash=True)
    s.line([(sv["r"], mp["cy"]), (mp["x"], mp["cy"])], end="open")
    ex = s.cls(590, mr["b"] + 26, 242, "BaseReportExporter", [], ["+ generate(): bytes"], stereo="abstract", pal="teal", italic=True,
               ital_methods={"+ generate(): bytes"})
    s.line([(sv["r"], sv["b"] - 14), (573, sv["b"] - 14), (573, ex["cy"]), (ex["x"], ex["cy"])], end="open", dash=True)
    # engines
    ye = max(r3["b"], ex["b"], sv["b"]) + 46
    w4, g4 = 200, 8
    xs = [8 + k * (w4 + g4) for k in range(4)]
    en = [s.cls(x, ye, w4, n, a, m, pal="teal") for x, (n, a, m) in zip(xs, [
        ("BurnRateForecaster", ["- _current_balance", "- _pending_fixed_bills", "- _lookback_days = 30", "- _safety_buffer"],
         ["- _estimate_methods()", "+ compute(df)"]),
        ("SpendingAnomalyDetector", ["- _z_threshold = 3.5", "- _iqr_k = 1.5", "- _min_amount = 100000", "- _min_group_size = 8"],
         ["+ evaluate_candidate()", "+ compute(df)"]),
        ("FinancialHealthScorer", ["- _monthly_budget_limit", "- _income_mtd", "- _days_until_", "      exhaustion"],
         ["- _collect_raw_", "      components()"]),
        ("MLRiskClassifier", ["- _model_provider", "- _model_name", "- _window_days = 60", "- _min_history_days"],
         ["- _features(df)", "+ compute(df)"])])]
    by = ye - 22
    s.line([(sv["cx"], sv["b"]), (sv["cx"], by)], dash=True)
    s.line([(en[0]["cx"], by), (en[3]["cx"], by)], dash=True)
    for e in en:
        s.line([(e["cx"], by), (e["cx"], ye)], end="open", dash=True)
    yr = en[0]["b"] + 40
    rs = [s.cls(x, yr, w4, n, a, [], pal="blue") for x, (n, a) in zip(xs, [
        ("BurnRateResult", ["+ daily_burn_rate", "+ days_until_exhaustion", "+ predicted_", "      exhaustion_date", "+ method_comparison"]),
        ("AnomalyResult", ["+ total_analyzed", "+ anomaly_count", "+ groups", "+ anomalies", ""]),
        ("HealthScoreResult", ["+ financial_health_score", "+ risk_level", "+ components", "+ saving_recommendation", ""]),
        ("MLRiskResult", ["+ risk_probability", "+ risk_level", "+ risk_factors", "+ disclaimer", ""])])]
    for e, r in zip(en, rs):
        down(s, e, r)
    s.text(en[0]["cx"] + 8, yr - 14, "«create»", 13)
    ya = rs[0]["b"] + 46
    ar = s.cls(276, ya, 280, "AnalysisResult", ["+ status: AnalysisStatus", "+ meta: EngineMeta"], ["+ to_dict()"], stereo="dataclass, frozen",
               pal="teal")
    bb = rs[0]["b"] + 20
    for r in rs:
        s.line([(r["cx"], r["b"]), (r["cx"], bb)])
    s.line([(rs[0]["cx"], bb), (rs[3]["cx"], bb)])
    s.line([(ar["cx"], bb), (ar["cx"], ar["y"])], end="tri")
    em = s.cls(592, ya, 240, "EngineMeta", ["+ engine, version, method", "+ params, reference_date", "+ warnings"], [], stereo="dataclass, frozen",
               pal="teal")
    s.line([(ar["r"], ya + 66), (em["x"], ya + 66)], end="open")
    s.h = int(max(ar["b"], em["b"]) + 10)
    s.render("hinh17_lop_phan_tich")


# =============================================================================== sequences
def hinh18():
    seq("hinh18_tuan_tu_dang_nhap", [("Client", "", 60, 92), ("TokenObtainPairView", "SimpleJWT", 240, 168),
                                     ("JWTAuthentication", "+ permission", 440, 160), ("View nghiệp vụ", "", 610, 126),
                                     ("CSDL", "user_account", 764, 116)], [
        ("msg", 0, 1, "POST /auth/login/"), ("msg", 1, 4, "tìm tài khoản theo email, so mật khẩu đã băm"),
        ("open", "alt  [sai mật khẩu hoặc tài khoản bị khóa]"), ("ret", 1, 0, "HTTP 401"),
        ("else", "[hợp lệ]"), ("ret", 1, 0, "access, refresh"), ("close",),
        ("msg", 0, 2, "GET /wallets/ + Authorization: Bearer <access>"), ("self", 2, "kiểm tra chữ ký, hạn dùng"),
        ("msg", 2, 4, "đọc tài khoản theo user_id trong token"),
        ("open", "alt  [token sai, hết hạn hoặc tài khoản bị khóa]"), ("ret", 2, 0, "HTTP 401"),
        ("else", "[không đủ quyền]"), ("ret", 2, 0, "HTTP 403"),
        ("else", "[được phép]"), ("msg", 2, 3, "request.user"), ("msg", 3, 4, "lọc theo user_id"),
        ("ret", 3, 0, "HTTP 200 + JSON"), ("close",)])


def hinh19():
    seq("hinh19_tuan_tu_chuyen_tien", [("Client", "", 54, 90), ("WalletTransferAPIView", "+ Serializer", 224, 180),
                                       ("WalletService", "", 440, 130), ("WalletRepository", "+ CSDL", 616, 140),
                                       ("Transaction", "Repository", 768, 116)], [
        ("msg", 0, 1, "POST /wallets/transfer/"), ("msg", 1, 2, "transfer_between_wallets()"),
        ("open", "critical: @transaction.atomic"), ("self", 2, "ví nguồn ≠ ví đích, số tiền > 0"),
        ("msg", 2, 3, "khóa ví có ID nhỏ hơn"), ("msg", 2, 3, "khóa ví còn lại"),
        ("open", "alt  [ví nguồn không đủ tiền]"), ("ret", 2, 1, "InsufficientBalance"), ("ret", 1, 0, "HTTP 400"),
        ("else", "[đủ tiền]"), ("msg", 2, 3, "trừ ví nguồn"), ("msg", 2, 3, "cộng ví đích"),
        ("msg", 2, 4, "tạo giao dịch loại TRANSFER"), ("close",), ("close",),
        ("ret", 2, 1, "giao dịch và hai ví"), ("ret", 1, 0, "HTTP 200 + JSON")])


def hinh22():
    seq("hinh22_tuan_tu_suc_khoe", [("Client", "", 46, 78), ("FinancialHealth", "ScoreAPIView", 152, 112), ("AnalyticsService", "", 300, 134),
                                    ("Repository", "3 lớp", 452, 104), ("BurnRate", "Forecaster", 580, 104),
                                    ("FinancialHealth", "Scorer", 704, 116), ("Saving", "Strategy", 797, 62)], [
        ("msg", 0, 1, "GET"), ("msg", 1, 2, "financial_health()"),
        ("msg", 2, 3, "đọc dữ liệu 30 ngày"), ("ret", 3, 2, "số dư, hóa đơn, chi"),
        ("msg", 2, 4, "analyze(giao dịch 30 ngày)"), ("ret", 4, 2, "số ngày còn trụ, hạn mức/ngày"),
        ("msg", 2, 3, "đọc dữ liệu tháng"), ("ret", 3, 2, "hạn mức, thu, chi"),
        ("msg", 2, 5, "analyze(giao dịch trong tháng)"), ("self", 5, "tính điểm"),
        ("msg", 5, 6, "hạn mức"), ("ret", 6, 5, "lời khuyên"), ("ret", 5, 2, "HealthScoreResult"),
        ("ret", 2, 1, "kết quả"), ("ret", 1, 0, "JSON")])


# =============================================================================== flowcharts
def _arrow(s, pts, lab=None, pos=None, anchor="start"):
    s.line(pts, end="arrow")
    if lab:
        s.text(pos[0], pos[1], lab, 13.5, 700, anchor, "#404040")


def hinh20():
    s = Svg(840, 700)
    cx, rx = 290, 670
    step(s, cx, 28, 330, 38, ["POST /recurring-bills/{id}/pay/"], "gray", 19)
    step(s, cx, 84, 330, 36, ["Khóa dòng hóa đơn (FOR UPDATE)"])
    q = [(152, ["Hóa đơn tồn tại và", "thuộc sinh viên này?"], "không", ["HTTP 404", "resource_not_found"]),
         (240, ["Đã thanh toán", "trong kỳ hiện tại?"], "có", ["HTTP 400, báo hóa đơn", "đã thanh toán trong kỳ"]),
         (328, ["Có ví trong yêu cầu", "hoặc ví mặc định?"], "không", ["HTTP 400, yêu cầu", "truyền wallet_id"])]
    _arrow(s, [(cx, 47), (cx, 66)])
    prev = 102
    for y, t, side, out in q:
        _arrow(s, [(cx, prev), (cx, y - 34)])
        diamond(s, cx, y, 300, 68, t)
        step(s, rx, y, 240, 48, out, "orange")
        _arrow(s, [(cx + 150, y), (rx - 120, y)], side, (cx + 158, y - 7))
        s.text(cx + 8, y + 48, "không" if side == "có" else "có", 13.5, 700, fill="#404040")
        prev = y + 34
    _arrow(s, [(cx, prev), (cx, 382)])
    step(s, cx, 404, 330, 44, ["*record_transaction()", "ghi khoản chi như ở Hình 6"])
    _arrow(s, [(cx, 426), (cx, 448)])
    diamond(s, cx, 480, 260, 64, ["Ví đủ số dư?"])
    step(s, rx, 480, 240, 48, ["HTTP 400, hủy toàn bộ", "insufficient_balance"], "orange")
    _arrow(s, [(cx + 130, 480), (rx - 120, 480)], "không", (cx + 138, 473))
    s.text(cx + 8, 526, "có", 13.5, 700, fill="#404040")
    _arrow(s, [(cx, 512), (cx, 534)])
    step(s, cx, 556, 330, 44, ["status = PAID, last_paid_at = bây giờ", "HTTP 200, trả hóa đơn và giao dịch"], "green", 19)
    s.h = 588
    s.render("hinh20_luong_hoa_don")


def hinh21():
    s = Svg(840, 520)
    cx, rx = 270, 660
    step(s, cx, 32, 400, 46, ["Hạn mức vừa đổi: ghi, sửa, xóa khoản chi", "hoặc sửa hạn mức, ngưỡng"], "gray", 22)
    _arrow(s, [(cx, 55), (cx, 80)])
    step(s, cx, 106, 400, 52, ["trước = đã chi cũ × 100 / hạn mức cũ", "sau = đã chi mới × 100 / hạn mức mới"])
    _arrow(s, [(cx, 132), (cx, 156)])
    diamond(s, cx, 206, 400, 100, ["trước < ngưỡng ≤ sau", "và ngưỡng < 100% ?"])
    step(s, rx, 206, 270, 50, ["*Tạo cảnh báo WARNING_80", "gắn hạn mức và giao dịch"], "orange")
    _arrow(s, [(cx + 200, 206), (rx - 135, 206)], "có", (cx + 208, 199))
    _arrow(s, [(cx, 256), (cx, 318)], "không", (cx + 8, 276))
    s.line([(rx, 231), (rx, 294), (cx, 294)], end="arrow")
    diamond(s, cx, 364, 360, 92, ["trước < 100% ≤ sau ?"])
    step(s, rx, 364, 270, 50, ["*Tạo cảnh báo CRITICAL", "gắn hạn mức và giao dịch"], "orange")
    _arrow(s, [(cx + 180, 364), (rx - 135, 364)], "có", (cx + 188, 357))
    _arrow(s, [(cx, 410), (cx, 470)], "không", (cx + 8, 430))
    s.line([(rx, 389), (rx, 448), (cx, 448)], end="arrow")
    step(s, cx, 494, 400, 46, ["Trả về danh sách cảnh báo vừa tạo", "(0, 1 hoặc 2 cảnh báo)"], "green", 22)
    s.h = 526
    s.render("hinh21_luong_canh_bao")


def hinh23():
    s = Svg(840, 1000)
    cx, rx, w = 270, 660, 420
    step(s, cx, 30, w, 46, ["Khoản chi, tổng số dư các ví, hóa đơn đang chờ,", "ngày tham chiếu"], "gray", 22)
    _arrow(s, [(cx, 53), (cx, 76)])
    step(s, cx, 104, w, 56, ["*validate_transactions, preprocess", "đổi sang giờ Việt Nam, lấy 30 ngày, tách khoản cố định"])
    _arrow(s, [(cx, 132), (cx, 154)])
    qs = [(196, ["số dư khả dụng =", "số dư − hóa đơn chờ ≤ 0 ?"], "có", ["*NON_POSITIVE_BALANCE", "ngày cạn = ngày tham chiếu"]),
          (302, ["≥ 7 ngày quan sát và", "≥ 3 ngày có chi (hoặc 0) ?"], "không", ["*INSUFFICIENT_DATA", "không dự báo ngày cạn"]),
          (408, ["Có chi biến đổi", "trong cửa sổ?"], "không", ["*ZERO_BURN", "ví không cạn, không có ngày"])]
    for i, (y, t, side, out) in enumerate(qs):
        diamond(s, cx, y, 320, 84, t)
        step(s, rx, y, 270, 50, out, "orange")
        _arrow(s, [(cx + 160, y), (rx - 135, y)], side, (cx + 168, y - 7))
        _arrow(s, [(cx, y + 42), (cx, y + 64)], "không" if side == "có" else "có", (cx + 8, y + 58))
    step(s, cx, 502, w, 60, ["*Tính 4 ước lượng trên chuỗi chi theo ngày", "trung bình, EWM 7 ngày, hồi quy tuyến tính, Huber"])
    _arrow(s, [(cx, 532), (cx, 556)])
    diamond(s, cx, 600, 340, 88, ["≥ 14 ngày quan sát và", "Huber cho giá trị > 0 ?"])
    step(s, rx, 600, 270, 50, ["*Dùng trung bình", "kèm cảnh báo nếu Huber hỏng"], "yellow")
    _arrow(s, [(cx + 170, 600), (rx - 135, 600)], "không", (cx + 178, 593))
    _arrow(s, [(cx, 644), (cx, 676)], "có", (cx + 8, 664))
    step(s, cx, 698, w, 44, ["*Dùng Huber tại ngày cuối cửa sổ"], "yellow")
    _arrow(s, [(cx, 720), (cx, 756)])
    s.line([(rx, 625), (rx, 738), (cx, 738)], end="arrow")
    step(s, cx, 782, w, 52, ["*số ngày còn trụ = ⌊số dư khả dụng / chi mỗi ngày⌋", "hạn mức gợi ý = số dư khả dụng / số ngày còn lại của tháng"])
    _arrow(s, [(cx, 808), (cx, 830)])
    diamond(s, cx, 868, 300, 76, ["Trên 365 ngày?"])
    step(s, rx, 868, 270, 50, ["*OK, beyond_horizon", "quá xa nên không nêu ngày"], "orange")
    _arrow(s, [(cx + 150, 868), (rx - 135, 868)], "có", (cx + 158, 861))
    _arrow(s, [(cx, 906), (cx, 932)], "không", (cx + 8, 924))
    step(s, cx, 958, w, 50, ["*OK: ngày cạn = ngày tham chiếu + số ngày còn trụ", "nguy cấp nếu rơi trước ngày cuối tháng"], "green", 22)
    s.h = 992
    s.render("hinh23_luong_du_bao")


def hinh24():
    s = Svg(840, 900)
    cx, rx, w = 270, 660, 420
    step(s, cx, 30, w, 46, ["Khoản chi mới x và toàn bộ lịch sử chi", "của sinh viên"], "gray", 22)
    _arrow(s, [(cx, 53), (cx, 76)])
    diamond(s, cx, 114, 320, 76, ["x thuộc danh mục", "cố định (tiền phòng…)?"])
    step(s, rx, 114, 270, 50, ["*Không gắn cờ", "khoản cố định vốn lớn sẵn"], "green")
    _arrow(s, [(cx + 160, 114), (rx - 135, 114)], "có", (cx + 168, 107))
    _arrow(s, [(cx, 152), (cx, 180)], "không", (cx + 8, 171))
    step(s, cx, 206, w, 52, ["Bỏ khoản cố định, khoản sau ngày tham chiếu", "và chính khoản đang xét khỏi lịch sử"])
    _arrow(s, [(cx, 232), (cx, 254)])
    diamond(s, cx, 294, 320, 80, ["Cùng danh mục", "có ≥ 8 khoản?"])
    diamond(s, rx, 294, 270, 80, ["Toàn bộ chi biến", "đổi ≥ 20 khoản?"])
    _arrow(s, [(cx + 160, 294), (rx - 135, 294)], "không", (cx + 168, 287))
    _arrow(s, [(cx, 334), (cx, 372)], "có", (cx + 8, 353))
    step(s, cx, 396, 260, 48, ["Nhóm so sánh:", "cùng danh mục"], "yellow")
    step(s, 560, 396, 180, 48, ["Nhóm so sánh:", "toàn bộ khoản chi"], "yellow")
    step(s, 752, 396, 160, 48, ["*Không gắn cờ", "chưa đủ dữ liệu"], "green")
    _arrow(s, [(rx - 60, 316), (rx - 60, 372)], "có", (rx - 52, 356))
    _arrow(s, [(rx + 90, 308), (rx + 90, 372)], "không", (rx + 98, 356))
    _arrow(s, [(cx, 420), (cx, 460)])
    s.line([(560, 420), (560, 440), (cx, 440)], end="arrow")
    step(s, cx, 486, w, 52, ["Tính trung vị, MAD, Q1, Q3 của nhóm", "rào = Q3 + 1,5 × (Q3 − Q1)"])
    _arrow(s, [(cx, 512), (cx, 534)])
    diamond(s, cx, 568, 260, 68, ["MAD > 0 ?"])
    _arrow(s, [(cx, 602), (cx, 632)], "có", (cx + 8, 622))
    _arrow(s, [(cx + 130, 568), (rx, 568), (rx, 632)], "không", (cx + 138, 561))
    step(s, cx, 670, w, 76, ["*M = 0,6745 × (x − trung vị) / MAD", "điều kiện: M ≥ 3,5 và x > rào", "và x ≥ 100.000 đ"], "yellow")
    step(s, rx, 670, 300, 76, ["*Luật dự phòng khi MAD = 0", "điều kiện: x ≥ 3 × trung vị và x > rào", "và x ≥ 100.000 đ"], "yellow")
    _arrow(s, [(cx, 708), (cx, 744)])
    s.line([(rx, 708), (rx, 726), (cx, 726)], end="arrow")
    diamond(s, cx, 780, 300, 72, ["Thỏa tất cả điều kiện?"])
    step(s, rx, 780, 270, 50, ["*Bình thường", "vẫn lưu điểm M"], "green")
    _arrow(s, [(cx + 150, 780), (rx - 135, 780)], "không", (cx + 158, 773))
    _arrow(s, [(cx, 816), (cx, 842)], "có", (cx + 8, 834))
    step(s, cx, 868, w, 50, ["*is_anomaly = True, lưu điểm và lý do bằng tiếng Việt", "tạo cảnh báo ANOMALY cho sinh viên"], "orange", 22)
    s.h = 902
    s.render("hinh24_luong_bat_thuong")


ALL = (hinh12, hinh13, hinh14, hinh15, hinh16, hinh17, hinh18, hinh19, hinh20, hinh21, hinh22, hinh23, hinh24)
if __name__ == "__main__":
    only = set(sys.argv[2:])
    for fn in ALL:
        if not only or fn.__name__ in only:
            fn()
