"""Element 5 (landmarks): engraved-inscription masks (white letters on black) -> data/05_landmarks/text/*.png

Run: python -I scripts/05_landmarks_text.py
Rendered by the local Microsoft Edge in headless mode, because it shapes Tamil / Telugu / Kannada correctly (Nirmala UI);
Pillow / Blender text cannot. The masks drive the incised-letter shading (dark fill + bump) in the stone materials.
Texts are the memorial's public inscriptions as seen in the reference photos (reference/05_landmarks/warmem_*), re-set in
system fonts; the regional-language faces carry the word "victory" with the war years, as on the real shaft.
"""
import os
import subprocess
import tempfile

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ART, "data", "05_landmarks", "text")
os.makedirs(OUT, exist_ok=True)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SERIF = "'Times New Roman','Georgia',serif"
SANS = "'Segoe UI','Arial',sans-serif"
INDIC = "'Nirmala UI','Latha',sans-serif"


def page(w, h, body, css=""):
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;width:{w}px;height:{h}px;overflow:hidden;background:#000;color:#fff}}
.c{{position:absolute;left:0;right:0;text-align:center;white-space:nowrap}}
{css}</style></head><body>{body}</body></html>"""


def panel3(top, mid, bot, font, w=600, h=1120, size=110, msize=None, ls=6):
    msize = msize or size
    return page(w, h, f"""<div class="c" style="top:{int(h*0.13)}px;font:500 {size}px {font};letter-spacing:{ls}px">{top}</div>
<div class="c" style="top:{int(h*0.43)}px;font:500 {msize}px {font};letter-spacing:{ls}px">{mid}</div>
<div class="c" style="top:{int(h*0.73)}px;font:500 {size}px {font};letter-spacing:{ls}px">{bot}</div>""")


def lines(ls_, w, h, size, font, weight=500, top=0.08, step=None, spacing=3, align="center", left=0.04):
    step = step or (1 - 2 * top) / max(len(ls_), 1)
    out = []
    for i, t in enumerate(ls_):
        st = f"top:{int(h * (top + i * step))}px;font:{weight} {size}px {font};letter-spacing:{spacing}px"
        if align == "left":
            out.append(f'<div style="position:absolute;left:{int(w*left)}px;white-space:nowrap;{st}">{t}</div>')
        else:
            out.append(f'<div class="c" style="{st}">{t}</div>')
    return page(w, h, "".join(out))


TA_NUM = str.maketrans("0123456789", "௦௧௨௩௪௫௬௭௮௯")
UNITS_W = ["73RD CARNATIC INFANTRY", "75TH CARNATIC INFANTRY", "79TH CARNATIC INFANTRY", "80TH CARNATIC INFANTRY",
           "83RD WALLAJAHBAD LIGHT INFANTRY", "86TH CARNATIC INFANTRY", "61ST (K.G.O.) PIONEERS", "64TH PIONEERS",
           "MADRAS SAPPERS & MINERS", "26TH LIGHT CAVALRY", "27TH LIGHT CAVALRY", "28TH LIGHT CAVALRY"]
UNITS_E = ["81ST PIONEERS", "88TH CARNATIC INFANTRY", "1ST MADRAS PIONEERS", "MADRAS PIONEERS",
           "99TH DECCAN INFANTRY", "MADRAS DESPATCH RIDERS", "MADRAS ARTILLERY VOLUNTEERS", "SIGNALS", "R.A.S.C.",
           "R.A.O.C.", "INDIAN ARMY MEDICAL CORPS", "LABOUR CORPS"]
JOBS = {
    "wm_eng_upper": panel3("1914", "VICTORY", "1918", SERIF),
    "wm_eng_lower": panel3("1939", "VICTORY", "1945", SERIF, h=1940),
    "wm_tam_upper": panel3("1914".translate(TA_NUM), "வெற்றி", "1918".translate(TA_NUM), INDIC, size=96, ls=2),
    "wm_tam_lower": panel3("1939".translate(TA_NUM), "வெற்றி", "1945".translate(TA_NUM), INDIC, h=1940, size=96, ls=2),
    "wm_tel_upper": panel3("1914", "విజయము", "1918", INDIC, size=96, ls=2),
    "wm_tel_lower": panel3("1939", "విజయము", "1945", INDIC, h=1940, size=96, ls=2),
    "wm_kan_upper": panel3("1914", "ವಿಜಯ", "1918", INDIC, size=96, ls=2),
    "wm_kan_lower": panel3("1939", "ವಿಜಯ", "1945", INDIC, h=1940, size=96, ls=2),
    "wm_war_memorial": lines(["WAR MEMORIAL"], 2048, 256, 150, SANS, 700, top=0.14, spacing=8),
    "wm_dedication": lines(["TO THE MEMORY OF ALL THOSE FROM THE", "MADRAS PRESIDENCY WHO LOST THEIR",
                            "LIVES IN THE SERVICE OF THE NATION", "AND POST INDEPENDENCE MARTYRS"],
                           2400, 900, 100, SANS, 500, top=0.10, spacing=5),
    "wm_units_w": lines(["COMBATANT UNITS RECRUITED IN THE MADRAS PRESIDENCY", "THAT TOOK PART IN THE GREAT WAR 1914-1918"]
                        + UNITS_W, 2400, 750, 44, SANS, 500, top=0.03, step=0.068, spacing=2, align="left"),
    "wm_units_e": lines(["COMBATANT UNITS RECRUITED IN THE MADRAS PRESIDENCY", "THAT TOOK PART IN THE GREAT WAR 1939-1945"]
                        + UNITS_E, 2400, 750, 44, SANS, 500, top=0.03, step=0.068, spacing=2, align="left"),
    "wm_pier_1971": lines(["1971", "", "INDO PAKISTAN", "WAR", "", "LONGEWALA", "BASANTAR", "CHHAMB", "KHULNA"],
                          800, 1100, 64, SANS, 500, top=0.04, step=0.1, spacing=2),
    "wm_pier_1947": lines(["1947-48", "", "JAMMU &amp; KASHMIR", "OPERATIONS", "", "TITHWAL", "POONCH", "ZOJI LA", "URI"],
                          800, 1100, 64, SANS, 500, top=0.04, step=0.1, spacing=2),
    "wm_tam_plinth": lines(["பெரும் போர்களில் உயிர் நீத்த", "சென்னை மாகாண வீரர்களின் நினைவாக"], 2400, 600, 92, INDIC, 600,
                           top=0.12, step=0.42, spacing=2),
}
tmp = tempfile.mkdtemp()
for name, html in JOBS.items():
    import re
    w = int(re.search(r"html,body\{margin:0;width:(\d+)px;height:(\d+)px", html).group(1))
    h = int(re.search(r"html,body\{margin:0;width:(\d+)px;height:(\d+)px", html).group(2))
    hp = os.path.join(tmp, name + ".html")
    open(hp, "w", encoding="utf-8").write(html)
    out = os.path.join(OUT, name + ".png")
    subprocess.run([EDGE, "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                    f"--screenshot={out}", f"--window-size={w},{h}", "file:///" + hp.replace("\\", "/")], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    print(name, os.path.exists(out), flush=True)
