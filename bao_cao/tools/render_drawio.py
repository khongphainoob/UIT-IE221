"""Render the first page of a .drawio file to PNG with the draw.io viewer in headless Chromium.

Usage: python render_drawio.py input.drawio output.png [scale]
The diagram XML stays in the local browser; only the viewer script is fetched from viewer.diagrams.net.
"""
import pathlib
import sys

from playwright.sync_api import sync_playwright

src = pathlib.Path(sys.argv[1])
out = pathlib.Path(sys.argv[2])
scale = float(sys.argv[3]) if len(sys.argv) > 3 else 2.0
xml = src.read_text(encoding="utf-8")

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(device_scale_factor=scale, viewport={"width": 6000, "height": 4000})
    pg.on("pageerror", lambda e: print("page error:", e))
    pg.set_content('<html><body style="margin:0;background:#fff">'
                   '<div id="d"></div></body></html>')
    pg.add_script_tag(url="https://viewer.diagrams.net/js/viewer-static.min.js")
    pg.evaluate("""(xml) => {
        const doc = mxUtils.parseXml(xml);
        new GraphViewer(document.getElementById('d'), doc.documentElement,
            {highlight: 'none', nav: false, toolbar: null, border: 20, resize: true, zoom: 1});
    }""", xml)
    pg.wait_for_selector("#d svg", state="attached", timeout=30000)
    pg.wait_for_timeout(1500)
    pg.locator("#d svg").first.screenshot(path=str(out))
    b.close()
print("wrote", out)
