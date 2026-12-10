"""Element 7: road-name boards, bus-stop name boards and an invented poster -> data/07_dressing/signs/*.png

Run: python -I scripts/07_dressing_signs.py
Headless Edge renders the HTML (Nirmala UI shapes Tamil correctly). Road and place names are the real public names of the
roads in the slice (not brands); the poster advertises an invented shop from element 6.
"""
import os
import subprocess
import tempfile

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ART, "data", "07_dressing", "signs")
os.makedirs(OUT, exist_ok=True)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
ROADS = [
    ("road_kamarajar", "காமராஜர் சாலை", "KAMARAJAR SALAI", "Chennai - 600 005"),
    ("road_wallajah", "வாலாஜா சாலை", "WALLAJAH ROAD", "Chennai - 600 002"),
    ("road_sivananda", "சுவாமி சிவானந்தா சாலை", "SWAMI SIVANANDA SALAI", "Chennai - 600 005"),
    ("road_vhr", "விக்டோரியா ஹாஸ்டல் சாலை", "VICTORIA HOSTEL ROAD", "Chennai - 600 005"),
    ("road_adams", "ஆடம்ஸ் தெரு", "ADAMS STREET", "Chennai - 600 002"),
    ("road_rajaji", "ராஜாஜி சாலை", "RAJAJI SALAI", "Chennai - 600 001"),
]
STOPS = [("stop_anna_square", "அண்ணா சதுக்கம்", "ANNA SQUARE"), ("stop_chepauk", "சேப்பாக்கம்", "CHEPAUK"),
         ("stop_war_memorial", "போர் நினைவுச் சின்னம்", "WAR MEMORIAL")]


def shot(html, out, w, h):
    tmp = tempfile.mkdtemp()
    hp = os.path.join(tmp, "s.html")
    open(hp, "w", encoding="utf-8").write(html)
    subprocess.run([EDGE, "--headless", "--disable-gpu", "--hide-scrollbars", f"--screenshot={out}", f"--window-size={w},{h}",
                    "file:///" + hp.replace("\\", "/")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    print(out, os.path.exists(out))


CSS = "html,body{margin:0;overflow:hidden;font-family:'Nirmala UI',sans-serif}"
for key, ta, en, pin in ROADS:
    w, h = 1200, 420
    fta = 96 if len(ta) < 14 else 66
    fen = 92 if len(en) < 17 else 62
    shot(f"""<!doctype html><html><head><meta charset="utf-8"><style>{CSS}
body{{width:{w}px;height:{h}px;background:#0a3d8f}}
.f{{position:absolute;inset:14px;border:6px solid #fff;border-radius:10px}}
.t{{position:absolute;top:40px;width:100%;text-align:center;color:#fff;font-size:{fta}px;font-weight:700;white-space:nowrap}}
.e{{position:absolute;top:185px;width:100%;text-align:center;color:#fff;font-size:{fen}px;font-weight:700;font-family:Arial,sans-serif;white-space:nowrap}}
.p{{position:absolute;top:310px;width:100%;text-align:center;color:#ffd84d;font-size:44px;font-family:Arial,sans-serif}}
</style></head><body><div class="f"></div><div class="t">{ta}</div><div class="e">{en}</div><div class="p">{pin}</div></body></html>""",
         os.path.join(OUT, key + ".png"), w, h)
for key, ta, en in STOPS:
    w, h = 1400, 300
    shot(f"""<!doctype html><html><head><meta charset="utf-8"><style>{CSS}
body{{width:{w}px;height:{h}px;background:#f2f2ee}}
.b{{position:absolute;left:0;right:0;top:0;height:70px;background:#0b6b2e;color:#fff;font:700 44px Arial;text-align:center;line-height:70px}}
.t{{position:absolute;top:84px;width:100%;text-align:center;color:#111;font-size:84px;font-weight:700}}
.e{{position:absolute;top:196px;width:100%;text-align:center;color:#c8141e;font:700 76px Arial}}
</style></head><body><div class="b">BUS STOP &nbsp; பேருந்து நிறுத்தம்</div><div class="t">{ta}</div><div class="e">{en}</div></body></html>""",
         os.path.join(OUT, key + ".png"), w, h)
w, h = 900, 1400
shot(f"""<!doctype html><html><head><meta charset="utf-8"><style>{CSS}
body{{width:{w}px;height:{h}px;background:linear-gradient(#f4c430,#e8620c)}}
.t{{position:absolute;top:120px;width:100%;text-align:center;color:#7a0d10;font-size:120px;font-weight:700}}
.e{{position:absolute;top:330px;width:100%;text-align:center;color:#fff;font:900 130px 'Arial Black',Arial}}
.l{{position:absolute;top:620px;left:60px;right:60px;text-align:center;color:#2b1a00;font:700 64px Arial}}
.c{{position:absolute;bottom:90px;width:100%;text-align:center;color:#fff;font:700 54px Arial}}
.cup{{position:absolute;top:820px;left:300px;width:300px;height:260px;border-radius:0 0 120px 120px;background:#fff;box-shadow:0 0 0 18px #7a0d10}}
</style></head><body><div class="t">காவேரி டீ</div><div class="e">KAVERI TEA</div>
<div class="l">Strong filter coffee &amp; tea<br>since 1978</div><div class="cup"></div><div class="c">Wallajah Road - Anna Square</div></body></html>""",
     os.path.join(OUT, "poster_kaveri_tea.png"), w, h)
