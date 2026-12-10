"""Fetch open reference photos (Wikimedia Commons) for element 4 (beach and sea, all water) into reference/04_beach_sea/.

Reference only: never used as textures. Writes SOURCES.md with URL, author and licence of each file.
Run: C:/AI/Miniforge3/envs/projecta-geo/python.exe 04_beach_sea_refs.py
"""
import json
import os
import re
import urllib.parse
import urllib.request
import urllib.error
import time

OUT = os.path.join(os.path.dirname(__file__), "..", "reference", "04_beach_sea")
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "ProjectA-reference-fetch/1.0 (reference photo collection)"}
API = "https://commons.wikimedia.org/w/api.php"
QUERIES = [
    ("waves", "Marina beach waves", 6),
    ("waves", "Marina beach sea Chennai", 5),
    ("waves", "Bay of Bengal Chennai waves", 4),
    ("waves", "Elliot beach waves", 2),
    ("sand", "Marina beach sand", 4),
    ("sand", "Marina beach footprints", 2),
    ("sand", "Marina beach morning", 3),
    ("sand", "Marina beach shore", 3),
    ("boats", "Marina beach fishing boats", 5),
    ("boats", "Catamaran kattumaram Chennai", 3),
    ("boats", "Chennai fishing boat beach", 3),
    ("boats", "Kattumaram", 2),
    ("prom", "Marina beach promenade", 3),
    ("prom", "Marina beach walkway", 2),
    ("cooum", "Cooum river pollution", 4),
    ("cooum", "Cooum river water hyacinth", 2),
    ("cooum", "Cooum river mouth", 3),
    ("cooum", "Cooum Chennai river", 3),
    ("cooum", "Buckingham Canal Chennai", 2),
]
OK_LIC = re.compile(r"^(cc0|cc-by|cc-by-sa|public domain|pd)", re.I)


def get(params):
    url = API + "?" + urllib.parse.urlencode(params)
    for i in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return json.load(r)
        except Exception as e:  # flaky network: retry
            print("retry", i, e, flush=True)
            time.sleep(5 + 10 * i)
    return {}


def fetch(url):
    for i in range(5):
        time.sleep(3 + 10 * i)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429:
                return None
        except Exception as e:  # timeouts: retry
            print("fetch retry", i, e, flush=True)
    return None


def strip(html):
    return re.sub(r"<[^>]+>", "", html or "").strip()


rows, seen = [], set()
for tag, q, n in QUERIES:
    res = get({"action": "query", "format": "json", "generator": "search", "gsrsearch": "filetype:bitmap " + q,
               "gsrnamespace": 6, "gsrlimit": 12, "prop": "imageinfo", "iiprop": "url|extmetadata|size",
               "iiurlwidth": 1280})
    pages = sorted(res.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    got = 0
    for p in pages:
        if got >= n or p["title"] in seen:
            continue
        ii = p["imageinfo"][0]
        md = ii.get("extmetadata", {})
        lic = strip(md.get("LicenseShortName", {}).get("value"))
        if not OK_LIC.match(lic.lower().replace(" ", "-").replace("cc-by-sa", "cc-by-sa")) and "CC" not in lic and "Public domain" not in lic:
            continue
        if ii.get("width", 0) < 800:
            continue
        seen.add(p["title"])
        name = f"{tag}_{len(rows) + 1:02d}" + os.path.splitext(urllib.parse.urlparse(ii["thumburl"]).path)[1].lower()
        data = fetch(ii["thumburl"])
        if data is None:
            continue
        open(os.path.join(OUT, name), "wb").write(data)
        rows.append((name, p["title"], ii["descriptionurl"], strip(md.get("Artist", {}).get("value")), lic,
                     strip(md.get("ImageDescription", {}).get("value"))[:160]))
        got += 1

with open(os.path.join(OUT, "SOURCES.md"), "w", encoding="utf-8") as f:
    f.write("# Element 4 (beach and sea, all water) references\n\nWikimedia Commons photos, downloaded as 1280 px previews. Reference only "
            "(looked at, never traced, projected or used as textures).\n\n| File | Commons page | Author | Licence | Description |\n|---|---|---|---|---|\n")
    for r in rows:
        f.write("| {} | [{}]({}) | {} | {} | {} |\n".format(r[0], r[1].replace("|", "/"), r[2], r[3].replace("|", "/"), r[4],
                                                     r[5].replace("|", "/").replace("\n", " ")))
print(len(rows), "files")
for r in rows:
    print(r[0], r[1], r[4])
