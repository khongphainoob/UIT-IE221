import html, pathlib, re
from playwright.sync_api import sync_playwright
txt = pathlib.Path('pytest_out.txt').read_text(encoding='utf-8', errors='replace')
lines = [("rootdir: D:\\UIT\\...\\ĐỒ ÁN" if l.startswith('rootdir') else l) for l in txt.splitlines() if l.strip()]
body = html.escape("PS D:\\UIT\\...\\ĐỒ ÁN> .\\.venv\\Scripts\\pytest.exe -q\n" + "\n".join(lines))
body = re.sub(r"(\d+ passed)", r"<b style='color:#15803d'>\1</b>", body)
page = f"<html><body style='margin:0;background:#fff'><pre style='font:15px Consolas,monospace;color:#1f2937;padding:18px 22px;margin:0;display:inline-block;border:1px solid #d1d5db'>{body}</pre></body></html>"
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(device_scale_factor=2, viewport={'width':1100,'height':800})
    pg.set_content(page); pg.locator('pre').screenshot(path='shots/p4_pytest.png'); b.close()
print('ok')
