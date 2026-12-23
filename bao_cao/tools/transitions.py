"""Add slide transitions (fade; push for the dark section slides) to a pptx in place."""
import re, shutil, sys, zipfile
src = sys.argv[1]
tmp = src + ".tmp"
with zipfile.ZipFile(src) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        data = zin.read(item.filename)
        m = re.fullmatch(r"ppt/slides/slide(\d+)\.xml", item.filename)
        if m:
            x = data.decode("utf-8")
            assert "<p:transition" not in x
            n = int(m.group(1))
            effect = '<p:push dir="u"/>' if n in (13, 14) else "<p:fade/>"
            x = x.replace("</p:clrMapOvr>", f'</p:clrMapOvr><p:transition spd="med">{effect}</p:transition>', 1)
            data = x.encode("utf-8")
        zout.writestr(item, data)
shutil.move(tmp, src)
print("transitions added")
