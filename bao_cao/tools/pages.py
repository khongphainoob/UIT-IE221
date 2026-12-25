"""Locate report landmarks in the exported PDF and write pages.json (printed page numbers, body starts at 1)."""
import json
import re
import sys

import pdfplumber

pdf_path, out_json = sys.argv[1], sys.argv[2]
keys = {
    "hinh1": "Hình 1.", "hinh2": "Hình 2.", "hinh3": "Hình 3.", "hinh4": "Hình 4.", "hinh5": "Hình 5.",
    "hinh6": "Hình 6.", "hinh7": "Hình 7.", "bang1": "Bảng 1. Khóa", "bang2": "Bảng 2. Phạm", "bang3": "Bảng 3. Kết",
    "bang4": "Bảng 4. Mô", "bang5": "Bảng 5. Từ", "bang6": "Bảng 6. Ví", "bang7": "Bảng 7. Mã", "bang8": "Bảng 8. Một",
    **{f"hinh{n}": f"Hình {n}." for n in range(8, 25)}, "ketluan": "KẾT LUẬN", "tltk": "TÀI LIỆU THAM KHẢO",
}
found = {}
with pdfplumber.open(pdf_path) as pdf:
    texts = [(p.extract_text() or "") for p in pdf.pages]
print("total pdf pages:", len(texts))
for i, t in enumerate(texts, start=1):
    m = re.search(r"Trang (\d+)", t)
    printed = int(m.group(1)) if m else None
    first = t.strip().splitlines()[0][:70] if t.strip() else ""
    print(f"pdf {i:2d} printed {printed} | {first}")
    for k, needle in keys.items():
        if k not in found and needle in t:
            found[k] = printed if printed else f"pdf{i}"
print(found)
json.dump(found, open(out_json, "w", encoding="utf-8"), ensure_ascii=False)
