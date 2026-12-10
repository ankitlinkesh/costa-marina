"""Generate invented Tamil Nadu number-plate atlases for element 8 (vehicles): python -I scripts/08_plates.py
assets/vehicles/_plates/plates_<white|yellow>_<1line|2line>.png: 4 x 8 cells, each an invented plate in the Tamil Nadu
format ("TN 09 AX 4821"; Chennai RTO codes, random letters and digits - no real registration intended).
White = private, yellow = commercial (taxi, goods).  The vehicle shaders pick a cell per instance.  Also writes
plates.json (the texts).  No third-party artwork; font = Windows Arial Bold.
"""
import json
import os
import random

from PIL import Image, ImageDraw, ImageFont

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ART, "assets", "vehicles", "_plates")
os.makedirs(OUT, exist_ok=True)
FONT = "C:/Windows/Fonts/arialbd.ttf"
COLS, ROWS = 4, 8
RTO = ["01", "02", "03", "04", "05", "06", "07", "09", "10", "11", "12", "13", "14", "18", "22", "85"]
LET = "ABCDEFGHJKLMNPRSTUVWXYZ"
rng = random.Random(8)
texts = []
for i in range(COLS * ROWS):
    texts.append(("TN", rng.choice(RTO), rng.choice(LET) + rng.choice(LET), "%04d" % rng.randint(1, 9999)))


def fit(draw, text, w, h, start):
    s = start
    while s > 8:
        f = ImageFont.truetype(FONT, s)
        b = draw.textbbox((0, 0), text, font=f)
        if b[2] - b[0] <= w and b[3] - b[1] <= h:
            return f, b
        s -= 2
    return ImageFont.truetype(FONT, 8), draw.textbbox((0, 0), text, font=ImageFont.truetype(FONT, 8))


def plate(cw, ch, colour, lines, t):
    im = Image.new("RGB", (cw, ch), colour)
    d = ImageDraw.Draw(im)
    bw = max(3, ch // 40)
    d.rounded_rectangle((bw, bw, cw - bw - 1, ch - bw - 1), radius=ch // 12, outline=(18, 18, 18), width=bw)
    # IND strip with a plain hologram square (blue-grey), as on Indian HSRP plates
    sw = int(ch * (0.22 if lines == 1 else 0.16))
    x0 = bw * 3
    d.rectangle((x0, bw * 3, x0 + sw, ch - bw * 3), fill=(232, 232, 236) if colour[2] > 100 else (238, 210, 40))
    d.ellipse((x0 + sw * 0.15, bw * 4, x0 + sw * 0.85, bw * 4 + sw * 0.7), fill=(120, 140, 175))
    fi, b = fit(d, "IND", sw * 0.9, ch * 0.2, int(ch * 0.25))
    d.text((x0 + (sw - (b[2] - b[0])) / 2 - b[0], ch - bw * 4 - (b[3] - b[1]) - b[1]), "IND", font=fi, fill=(30, 50, 110))
    tx0 = x0 + sw + bw * 3
    tw = cw - tx0 - bw * 4
    if lines == 1:
        s = f"{t[0]} {t[1]} {t[2]} {t[3]}"
        f, b = fit(d, s, tw, ch * 0.62, int(ch * 0.8))
        d.text((tx0 + (tw - (b[2] - b[0])) / 2 - b[0], (ch - (b[3] - b[1])) / 2 - b[1]), s, font=f, fill=(15, 15, 15))
    else:
        for k, s in enumerate((f"{t[0]} {t[1]}", f"{t[2]} {t[3]}")):
            f, b = fit(d, s, tw, ch * 0.36, int(ch * 0.45))
            y = ch * (0.08 + 0.46 * k)
            d.text((tx0 + (tw - (b[2] - b[0])) / 2 - b[0], y + (ch * 0.42 - (b[3] - b[1])) / 2 - b[1]), s, font=f,
                   fill=(15, 15, 15))
    return im


for cname, colour in (("white", (240, 240, 236)), ("yellow", (236, 196, 32))):
    for lines, (cw, ch) in ((1, (1040, 240)), (2, (600, 300))):
        A = Image.new("RGB", (cw * COLS, ch * ROWS))
        for i, t in enumerate(texts):
            A.paste(plate(cw, ch, colour, lines, t), ((i % COLS) * cw, (i // COLS) * ch))
        A.save(os.path.join(OUT, f"plates_{cname}_{lines}line.png"))
json.dump({"cols": COLS, "rows": ROWS, "plates": [" ".join(t) for t in texts]}, open(os.path.join(OUT, "plates.json"), "w"), indent=1)
print("ok", OUT)
