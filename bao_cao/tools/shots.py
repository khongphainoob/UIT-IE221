"""Capture appendix screenshots from the running dev server (Swagger UI, dashboard, live API call)."""
import json
import pathlib
import sys
import urllib.request

from playwright.sync_api import sync_playwright

OUT = pathlib.Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8000"

req = urllib.request.Request(
    f"{BASE}/api/v1/auth/login/",
    data=json.dumps({"email": "24520001@gm.uit.edu.vn", "password": "Student@123"}).encode(),
    headers={"Content-Type": "application/json"},
)
token = json.load(urllib.request.urlopen(req))["access"]

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1400, "height": 900}, device_scale_factor=1.5)

    # 1. Swagger overview
    pg.goto(f"{BASE}/api/schema/swagger/")
    pg.wait_for_selector(".opblock", timeout=60000)
    pg.wait_for_timeout(1000)
    pg.screenshot(path=str(OUT / "p1_swagger.png"))
    # light code blocks: the report rules ask for light-mode code on screen
    pg.add_style_tag(content=(
        ".swagger-ui pre, .swagger-ui .microlight, .swagger-ui .highlight-code pre, .swagger-ui .curl-command pre"
        "{background:#f6f8fa !important;color:#1f2328 !important;border:1px solid #d0d7de !important}"
        ".swagger-ui pre span, .swagger-ui .microlight span{color:#1f2328 !important}"
        ".swagger-ui .copy-to-clipboard, .swagger-ui .download-contents{background:#d0d7de !important}"))

    # 2. Authorize then execute GET /analytics/burn-rate/
    pg.click("button.authorize")
    pg.wait_for_selector(".modal-ux input", timeout=10000)
    pg.fill(".modal-ux input", token)
    pg.click(".modal-ux button.authorize")
    pg.click(".modal-ux button.btn-done")
    op = pg.locator("#operations-5\\._Analytics___ML_Serving_Engine-analytics_burn_rate_retrieve")
    if op.count() == 0:
        op = pg.locator(".opblock-get:has(.opblock-summary-path[data-path='/api/v1/analytics/burn-rate/'])").first
    op.locator(".opblock-summary").first.click()
    op.locator("button.try-out__btn").click()
    op.locator("button.execute").click()
    op.locator(".responses-wrapper .live-responses-table").wait_for(timeout=30000)
    pg.wait_for_timeout(1500)
    # hide the curl block (it carries the bearer token) and response headers; show the whole JSON body
    pg.add_style_tag(content=(
        ".swagger-ui .curl-command, .swagger-ui .responses-inner h4, .swagger-ui .response-col_description h5:last-of-type,"
        " .swagger-ui .response-col_description .microlight + h5 ~ *{display:none !important}"
        ".swagger-ui .highlight-code > .microlight, .swagger-ui .microlight{max-height:none !important;overflow:visible !important}"))
    pg.wait_for_timeout(500)
    url_box = op.locator(".request-url").first.bounding_box()
    body = op.locator(".response-col_description .highlight-code").first
    bbox = body.bounding_box()
    sy = pg.evaluate("window.scrollY")
    x0 = op.bounding_box()["x"]
    pg.screenshot(path=str(OUT / "p2_burn_rate_swagger.png"), full_page=True,
                  clip={"x": x0, "y": url_box["y"] + sy - 30, "width": op.bounding_box()["width"],
                        "height": bbox["y"] + bbox["height"] - url_box["y"] + 40})

    # 3. Dashboard
    pg.goto(f"{BASE}/dashboard/?student=24520001")
    pg.wait_for_load_state("networkidle")
    pg.wait_for_timeout(2500)
    pg.screenshot(path=str(OUT / "p3_dashboard.png"), full_page=True)
    b.close()
print("ok")
