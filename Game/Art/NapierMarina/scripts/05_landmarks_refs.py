"""Fetch open reference photos (Wikimedia Commons) for element 5 (landmarks) into reference/05_landmarks/.

Reference only: never used as textures. Writes SOURCES.md with URL, author and licence of each file.
Run: C:/AI/Miniforge3/envs/projecta-geo/python.exe 05_landmarks_refs.py
"""
import json
import os
import re
import urllib.parse
import urllib.request
import urllib.error
import time

OUT = os.path.join(os.path.dirname(__file__), "..", "reference", "05_landmarks")
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "ProjectA-reference-fetch/1.0 (reference photo collection)"}
API = "https://commons.wikimedia.org/w/api.php"
QUERIES = [
    ("warmem", "Victory War Memorial Chennai", 12),
    ("warmem", "War Memorial Marina Chennai", 6),
    ("warmem", "Victory War Memorial Madras", 4),
    ("senate", "Senate House Chennai", 12),
    ("senate", "Senate House University of Madras", 8),
    ("senate", "Senate House Madras Chisholm", 4),
    ("chepauk", "Chepauk Palace", 12),
    ("chepauk", "Kalas Mahal", 6),
    ("chepauk", "Humayun Mahal Chepauk", 6),
    ("chepauk", "Chepauk Palace Chennai Ezhilagam", 4),
    ("presidency", "Presidency College Chennai", 12),
    ("presidency", "Presidency College Madras building", 6),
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
               "gsrnamespace": 6, "gsrlimit": 30, "prop": "imageinfo", "iiprop": "url|extmetadata|size",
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
    f.write("# Element 5 (landmarks) references\n\nWikimedia Commons photos, downloaded as 1280 px previews. Reference only "
            "(looked at, never traced, projected or used as textures).\n\n| File | Commons page | Author | Licence | Description |\n|---|---|---|---|---|\n")
    for r in rows:
        f.write("| {} | [{}]({}) | {} | {} | {} |\n".format(r[0], r[1].replace("|", "/"), r[2], r[3].replace("|", "/"), r[4],
                                                     r[5].replace("|", "/").replace("\n", " ")))
print(len(rows), "files")
for r in rows:
    print(r[0], r[1], r[4])
