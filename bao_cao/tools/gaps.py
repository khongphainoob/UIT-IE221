"""Print blank space at the bottom of each body page of the report PDF (cm)."""
import sys
import pdfplumber
cm = 72 / 2.54
pdf = pdfplumber.open(sys.argv[1])
for n in range(1, 12):
    pg = pdf.pages[n]
    ws = [x for x in pg.extract_words() if 2.6 * cm < x["top"] < 27.2 * cm]
    last = max([x["bottom"] for x in ws] + [i["bottom"] for i in pg.images])
    print(f"page {n}: gap {(27.16 * cm - last) / cm:.1f} cm")
