"""Element 6: shop signboards with INVENTED names (no real brands) -> data/06_buildings/signs/sign_XX.png

Run: python -I scripts/06_buildings_signs.py
Rendered by the local Microsoft Edge in headless mode (HTML -> PNG), because it shapes Tamil script correctly (Nirmala UI);
Pillow / Blender text cannot. Each board: Tamil name + English name + an invented trade line and a fake phone number,
in the flex-board colour schemes seen on Chennai streets (reference/06_buildings/street_03, street_06, bldg_*).
The images are generated here (no photos, no third-party artwork) and are free to ship.
"""
import os
import random
import subprocess
import tempfile

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ART, "data", "06_buildings", "signs")
os.makedirs(OUT, exist_ok=True)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
random.seed(66)

NAMES = [  # (English, Tamil, trade line)
    ("SRI LAKSHMI STORES", "ஸ்ரீ லட்சுமி ஸ்டோர்ஸ்", "Provisions & Oil"),
    ("ANBU MEDICALS", "அன்பு மெடிக்கல்ஸ்", "Chemists & Druggists"),
    ("KAVERI TEA STALL", "காவேரி டீ ஸ்டால்", "Tea - Coffee - Snacks"),
    ("SELVAM HARDWARES", "செல்வம் ஹார்டுவேர்ஸ்", "Paints - Pipes - Electricals"),
    ("MEENA TAILORS", "மீனா டெய்லர்ஸ்", "Ladies & Gents"),
    ("VELAN ELECTRICALS", "வேலன் எலக்ட்ரிகல்ஸ்", "Wiring - Motor Rewinding"),
    ("PONNI RICE MANDI", "பொன்னி அரிசி மண்டி", "Wholesale & Retail"),
    ("ARUL MOBILES", "அருள் மொபைல்ஸ்", "Sales & Service - Recharge"),
    ("THANGAM FANCY STORE", "தங்கம் பேன்சி ஸ்டோர்", "Bangles - Gifts - Toys"),
    ("KUMARAN BAKERY", "குமரன் பேக்கரி", "Cakes - Puffs - Sweets"),
    ("BHARATHI BOOK CENTRE", "பாரதி புக் சென்டர்", "Books - Stationery"),
    ("GANESH MESS", "கணேஷ் மெஸ்", "Meals Ready"),
    ("VASANTH OPTICALS", "வசந்த் ஆப்டிகல்ஸ்", "Eye Testing Free"),
    ("MALAR FLOWER SHOP", "மலர் பூக்கடை", "Garlands for all functions"),
    ("RAJA PRINTERS", "ராஜா பிரிண்டர்ஸ்", "Copies - Lamination - DTP"),
    ("KANNAN CYCLE MART", "கண்ணன் சைக்கிள் மார்ட்", "Sales - Service - Spares"),
    ("DEVI SILKS", "தேவி சில்க்ஸ்", "Sarees - Dhotis"),
    ("SIVASAKTHI TRADERS", "சிவசக்தி டிரேடர்ஸ்", "Plastic & Steel Items"),
    ("ANNAI HOTEL", "அன்னை ஹோட்டல்", "Veg - Non Veg"),
    ("ILANGO PHARMACY", "இளங்கோ பார்மசி", "Open 24 Hours"),
    ("NILA BEAUTY PARLOUR", "நிலா பியூட்டி பார்லர்", "Ladies Only"),
    ("ROYAL AUTO SPARES", "ராயல் ஆட்டோ ஸ்பேர்ஸ்", "Two Wheeler Spares"),
    ("NEW STAR FOOTWEAR", "நியூ ஸ்டார் புட்வேர்", "Chappals - Shoes"),
    ("KALAI TRAVELS", "கலை டிராவல்ஸ்", "Tickets - Tours - Taxi"),
    ("THAMARAI SWEETS", "தாமரை ஸ்வீட்ஸ்", "Pure Ghee Sweets"),
    ("EZHIL COMPUTERS", "எழில் கம்ப்யூட்டர்ஸ்", "Sales & Service"),
    ("VETRI STEEL CENTRE", "வெற்றி ஸ்டீல் சென்டர்", "Vessels - Furniture"),
    ("PANDIAN LODGE", "பாண்டியன் லாட்ஜ்", "Rooms Available - A/C"),
    ("MARINA TIFFIN CENTRE", "மெரினா டிபன் சென்டர்", "Idli - Dosa - Pongal"),
    ("SRI MURUGAN STORES", "ஸ்ரீ முருகன் ஸ்டோர்ஸ்", "Rice - Dhal - Provisions"),
    ("AMUDHA CLINIC", "அமுதா கிளினிக்", "Dr. K. Amudha M.B.B.S."),
    ("KARTHIK GLASS HOUSE", "கார்த்திக் கிளாஸ் ஹவுஸ்", "Glass - Plywood - Mirrors"),
    ("SENTHIL VESSELS", "செந்தில் பாத்திரக்கடை", "Brass - Copper - Steel"),
    ("MANI FRUIT STALL", "மணி பழக்கடை", "Fresh Fruits Daily"),
    ("POORNIMA TEXTILES", "பூர்ணிமா டெக்ஸ்டைல்ஸ்", "Readymades - Cut Pieces"),
    ("ABIRAMI CHICKEN CENTRE", "அபிராமி சிக்கன் சென்டர்", "Country Chicken"),
]
SCHEMES = [  # background, main text, Tamil text, accent band
    ("#f4c430", "#b3121b", "#1d1d6b", "#b3121b"), ("#1f3f8f", "#ffffff", "#ffe14d", "#e23b2e"),
    ("#c8141e", "#ffe14d", "#ffffff", "#1f1f1f"), ("#ffffff", "#0b6b2e", "#c8141e", "#0b6b2e"),
    ("#0b6b2e", "#ffffff", "#ffe14d", "#ffe14d"), ("#fafafa", "#1f3f8f", "#c8141e", "#f4c430"),
    ("#2b2b2b", "#f4c430", "#ffffff", "#c8141e"), ("#e8620c", "#ffffff", "#1d1d1d", "#ffffff"),
    ("#6b1f7a", "#ffffff", "#ffd84d", "#ffd84d"), ("#d9eaf7", "#0d2e6e", "#b3121b", "#0d2e6e"),
]


def html(en, ta, line, sch, w, h, phone):
    bg, fg, tf, ac = sch
    ken = min(1.0, 15.0 / max(len(en), 1))       # long names: smaller type so nothing overflows the board
    kta = min(1.0, 13.0 / max(len(ta), 1))
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;width:{w}px;height:{h}px;overflow:hidden;background:{bg};font-family:'Nirmala UI','Latha',sans-serif}}
.b{{position:absolute;inset:0;border:{h//28}px solid {ac};box-sizing:border-box}}
.ta{{position:absolute;left:0;right:0;top:{int(h*0.06)}px;text-align:center;color:{tf};font-weight:700;font-size:{int(h*0.30*kta)}px;white-space:nowrap}}
.en{{position:absolute;left:0;right:0;top:{int(h*0.40)}px;text-align:center;color:{fg};font-weight:900;font-size:{int(h*0.30*ken)}px;letter-spacing:2px;font-family:'Arial Black','Impact',sans-serif;white-space:nowrap}}
.ln{{position:absolute;left:0;right:0;bottom:{int(h*0.05)}px;text-align:center;color:{fg};font-size:{int(h*0.12)}px;font-family:Arial,sans-serif;white-space:nowrap}}
</style></head><body><div class="b"></div><div class="ta">{ta}</div><div class="en">{en}</div>
<div class="ln">{line} &nbsp;&#9742; {phone}</div></body></html>"""


tmp = tempfile.mkdtemp()
rows = []
for i, (en, ta, line) in enumerate(NAMES):
    sch = SCHEMES[i % len(SCHEMES)] if i < len(SCHEMES) else random.choice(SCHEMES)
    w, h = 1536, 320
    phone = f"044-2{random.randint(100, 999)} {random.randint(1000, 9999)}"
    hp = os.path.join(tmp, f"s{i}.html")
    open(hp, "w", encoding="utf-8").write(html(en, ta, line, sch, w, h, phone))
    out = os.path.join(OUT, f"sign_{i:02d}.png")
    subprocess.run([EDGE, "--headless", "--disable-gpu", "--hide-scrollbars", f"--screenshot={out}",
                    f"--window-size={w},{h}", "file:///" + hp.replace("\\", "/")], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    rows.append((os.path.basename(out), en, ta))
    print(out, os.path.exists(out), flush=True)
with open(os.path.join(OUT, "README.md"), "w", encoding="utf-8") as f:
    f.write("# Generated shop signboards (element 6)\n\nInvented shop names (no real brands), rendered by `scripts/06_buildings_signs.py`"
            " with headless Edge (Nirmala UI for Tamil). Phone numbers are fake.\n\n| file | English | Tamil |\n|---|---|---|\n")
    for r in rows:
        f.write(f"| {r[0]} | {r[1]} | {r[2]} |\n")
