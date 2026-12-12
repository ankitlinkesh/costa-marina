"""Element 6, redesigned streets: clean modern shop fascias with INVENTED names (no real brands)
-> data/06_buildings/signs_modern/<trade>_<i>.png + signs.json (trade, background colour)

Run: python -I scripts/06_buildings_signs_modern.py      (headless Edge shapes the Tamil text, as in 06_buildings_signs.py)
"""
import json
import os
import subprocess
import tempfile

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ART, "data", "06_buildings", "signs_modern")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
W, H = 1536, 320
SIGNS = [  # trade, English, Tamil, background, text, English font
    ("textile", "Devi Silks", "தேவி சில்க்ஸ்", "#5a1230", "#f3d9a4", "Georgia"),
    ("textile", "Poornima", "பூர்ணிமா", "#f4efe6", "#3a2a20", "Georgia"),
    ("textile", "Nila Studio", "நிலா ஸ்டுடியோ", "#1c1c1e", "#f5f2ec", "Segoe UI Light"),
    ("cafe", "Kaveri Coffee House", "காவேரி காபி ஹவுஸ்", "#2f2119", "#f2dcb8", "Georgia"),
    ("cafe", "Kumaran Bakery", "குமரன் பேக்கரி", "#f6ead6", "#7a3b16", "Georgia"),
    ("cafe", "Thamarai Sweets", "தாமரை ஸ்வீட்ஸ்", "#0f4a45", "#f6e3b0", "Georgia"),
    ("pharmacy", "Ilango Pharmacy", "இளங்கோ பார்மசி", "#ffffff", "#0b7a4b", "Segoe UI Semibold"),
    ("pharmacy", "Anbu Medicals", "அன்பு மெடிக்கல்ஸ்", "#0b6e5f", "#ffffff", "Segoe UI Semibold"),
    ("electronics", "Ezhil Digital", "எழில் டிஜிட்டல்", "#10141c", "#ffffff", "Segoe UI Semibold"),
    ("electronics", "Arul Mobiles", "அருள் மொபைல்ஸ்", "#f7f8fa", "#1746b0", "Segoe UI Semibold"),
    ("books", "Bharathi Books", "பாரதி புக்ஸ்", "#16324f", "#f5efe0", "Georgia"),
    ("books", "Malar Stationers", "மலர் ஸ்டேஷனர்ஸ்", "#e9ede4", "#2c4a34", "Georgia"),
]

os.makedirs(OUT, exist_ok=True)
tmp = tempfile.mkdtemp()
meta = []
for i, (trade, en, ta, bg, fg, font) in enumerate(SIGNS):
    k = min(1.0, 15 / len(en))
    page = (f'<!doctype html><meta charset="utf-8"><style>html,body{{margin:0;width:{W}px;height:{H}px;overflow:hidden;background:{bg};'
            f'color:{fg};text-align:center;white-space:nowrap}}.e{{position:absolute;inset:18px 0 auto;font:{int(150 * k)}px/170px "{font}"}}'
            f'.t{{position:absolute;inset:200px 0 auto;font:600 66px/90px "Nirmala UI"}}</style><div class=e>{en}</div><div class=t>{ta}</div>')
    src = os.path.join(tmp, f"{i}.html")
    with open(src, "w", encoding="utf-8") as f:
        f.write(page)
    name = f"{trade}_{i:02d}.png"
    png = os.path.join(OUT, name)
    subprocess.run([EDGE, "--headless", "--disable-gpu", "--hide-scrollbars", f"--screenshot={png}", f"--window-size={W},{H}",
                    "file:///" + src.replace("\\", "/")], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    assert os.path.getsize(png) > 1000, png
    meta.append({"file": name, "trade": trade, "bg": [int(bg[j:j + 2], 16) / 255 for j in (1, 3, 5)]})
with open(os.path.join(OUT, "signs.json"), "w", encoding="utf-8") as f:
    json.dump(meta, f, indent=1)
print(len(meta), "signs ->", OUT)