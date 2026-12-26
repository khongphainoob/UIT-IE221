"""Chụp Hình 9-12: kết quả ghi khoản chi trên Swagger UI, theo đúng thứ tự kịch bản demo.

Cần server đang chạy với dữ liệu seed_data. Script tạo một tài khoản sinh viên mới, nên chạy trên CSDL thử nghiệm.

    python shots_demo.py <thư mục ảnh> [http://127.0.0.1:8000]
"""
import datetime
import io
import json
import pathlib
import random
import sys
import urllib.request

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

OUT = pathlib.Path(sys.argv[1])
BASE = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8000"
CSS = (
    ".swagger-ui .microlight,.swagger-ui .microlight span,.swagger-ui textarea.body-param__text"
    "{background:#f6f8fa!important;color:#1f2328!important;font-size:15px!important;line-height:1.4!important}"
    ".swagger-ui .microlight{max-height:none!important;overflow:visible!important;border:1px solid #d0d7de}"
    ".swagger-ui .download-contents,.swagger-ui .copy-to-clipboard{display:none!important}"
)


def api(method, path, token=None, body=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{BASE}/api/v1{path}", method=method, headers=headers,
                                 data=json.dumps(body).encode() if body is not None else None)
    return json.load(urllib.request.urlopen(req, timeout=30))


def login(email, password):
    return api("POST", "/auth/login/", body={"email": email, "password": password})["access"]


def rows(payload):
    data = payload.get("data", payload)
    return data if isinstance(data, list) else data.get("results", data)


def shoot(browser, name, token, method, path, body=None, expect="200", contains=""):
    """Gọi API ngay trên Swagger UI rồi chụp thân yêu cầu và phản hồi (ẩn lệnh curl vì có token)."""
    pg = browser.new_page(viewport={"width": 1150, "height": 1000}, device_scale_factor=2)
    pg.goto(f"{BASE}/api/schema/swagger/")
    pg.wait_for_selector(".opblock", timeout=60000)
    pg.click("button.authorize")
    pg.fill(".modal-ux input", token)
    pg.click(".modal-ux button.authorize")
    pg.click(".modal-ux button.btn-done")
    op = pg.locator(f".opblock-{method.lower()}:has(.opblock-summary-path[data-path='{path}'])").first
    op.locator(".opblock-summary").first.click()
    op.locator("button.try-out__btn").click()
    if body is not None:
        area = op.locator("textarea.body-param__text")
        area.fill(json.dumps(body, ensure_ascii=False, indent=2))
    op.locator("button.execute").click()
    op.locator(".live-responses-table .response-col_status").nth(1).wait_for(timeout=30000)
    pg.wait_for_timeout(800)
    pg.add_style_tag(content=CSS)
    if body is not None:
        area.evaluate("e => { e.style.height = 'auto'; e.style.minHeight = '0'; e.style.height = (e.scrollHeight + 4) + 'px'; }")
    pg.wait_for_timeout(400)
    sy = pg.evaluate("window.scrollY")
    head = op.locator(".opblock-summary").first.bounding_box()
    parts = [("head", head)]
    if body is not None:
        parts.append(("body", area.bounding_box()))
    parts.append(("resp", op.locator(".live-responses-table .microlight").first.bounding_box()))
    status = op.locator(".live-responses-table tbody .response-col_status").first.inner_text().split()[0]
    text = op.locator(".live-responses-table .microlight").first.inner_text()
    assert status == expect and contains in text, f"{name}: nhận {status}, cần {expect}\n{text}"
    labels = {"head": None, "body": "Dữ liệu gửi lên", "resp": f"Phản hồi: HTTP {status}"}
    images = []
    for part, box in parts:
        raw = pg.screenshot(full_page=True, clip={"x": box["x"], "y": box["y"] + sy, "width": box["width"], "height": box["height"]})
        images.append((labels[part], Image.open(io.BytesIO(raw)).convert("RGB")))
    pg.close()
    stack(images, OUT / f"{name}.png")
    print(name, status, text[:1500])
    return status


def stack(images, path, gap=16, label_h=52):
    """Ghép các mảnh ảnh chụp thành một hình, kèm nhãn cho phần gửi lên và phần phản hồi."""
    width = max(im.width for _, im in images)
    height = sum(im.height + gap + (label_h if label else 0) for label, im in images)
    sheet = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("arialbd.ttf", 32)
    y = 0
    for label, im in images:
        if label:
            draw.text((4, y + 6), label, fill="#1f2328", font=font)
            y += label_h
        sheet.paste(im, (0, y))
        y += im.height + gap
    sheet.save(path)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now()
    code = f"2459{random.randint(1000, 9999)}"
    email = f"{code}@gm.uit.edu.vn"
    api("POST", "/auth/register/", body={"email": email, "student_code": code, "full_name": "Nguyễn Văn Demo",
                                         "password": "Demo@12345", "monthly_income_limit": "3000000.00"})
    token = login(email, "Demo@12345")
    wallet = api("POST", "/wallets/", token, {"name": "Tiền mặt", "wallet_type": "CASH", "balance": "2000000.00"})["data"]["id"]
    food = next(c["id"] for c in rows(api("GET", "/categories/", token)) if c["name"].startswith("Ăn uống"))
    api("POST", "/budgets/", token, {"category": food, "month": now.month, "year": now.year,
                                     "allocated_amount": "500000.00", "alert_threshold_pct": 80})

    def spend(amount, note, wallet_id=wallet):
        return {"wallet": wallet_id, "category": food, "transaction_type": "EXPENSE", "amount": amount, "note": note}

    api("POST", "/transactions/", token, spend("350000.00", "Đi chợ đầu tuần"))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        shoot(browser, "d1_ghi_khoan_chi", token, "POST", "/api/v1/transactions/", spend("60000.00", "Ăn tối"), "201", '"is_anomaly": false')
        shoot(browser, "d2_canh_bao", token, "GET", "/api/v1/alerts/", contains="WARNING_80")
        shoot(browser, "d3_khong_du_tien", token, "POST", "/api/v1/transactions/", spend("5000000.00", "Mua laptop"), "400", "insufficient_balance")
        sv = login("24520001@gm.uit.edu.vn", "Student@123")
        best = max(rows(api("GET", "/wallets/", sv)), key=lambda w: float(w["balance"]))["id"]
        shoot(browser, "d4_bat_thuong", sv, "POST", "/api/v1/transactions/", spend("1500000.00", "Liên hoan lớp", best),
              "201", '"is_anomaly": true')
        # trả dữ liệu mẫu về như cũ để chạy lại được nhiều lần
        spent = rows(api("GET", "/transactions/?search=Li%C3%AAn%20hoan%20l%E1%BB%9Bp", sv))[0]["id"]
        api("DELETE", f"/transactions/{spent}/", sv)
        browser.close()


if __name__ == "__main__":
    main()
