"""Fetch open reference photos (Wikimedia Commons) of the Marina roads (element 3) into reference/03_roads/.

Reference only: looked at for proportions, structure, materials and details; never traced, projected or used as textures.
Writes SOURCES.md with URL, author and licence of each file.
Run: C:/AI/Miniforge3/envs/projecta-geo/python.exe 03_roads_refs.py
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reference", "03_roads"))
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "ProjectA-reference-fetch/1.0 (reference photo collection)"}
API = "https://commons.wikimedia.org/w/api.php"
CATEGORIES = ["Category:Kamarajar Salai", "Category:Victory War Memorial, Chennai", "Category:Wallajah Road"]
SEARCHES = [("Kamarajar Salai", 15), ("Marina beach road Chennai", 12), ("Marina beach promenade", 10), ("Marina Beach Chennai walkway", 8),
            ("Victory War Memorial Chennai", 8), ("Wallajah Road Chennai", 6), ("Chepauk road", 5), ("Chennai road zebra crossing", 6),
            ("Chennai road median", 5), ("Chennai footpath kerb", 6), ("Beach Road Chennai", 8), ("Presidency College Chennai road", 4),
            ("Anna Square Chennai", 4), ("Rajaji Salai Chennai", 4), ("Marina Chennai traffic", 6)]
OK = ("cc0", "cc by", "cc-by", "public domain", "pd")


def get(params):
    url = API + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)


def fetch(url):
    for i in range(5):
        time.sleep(2 + 10 * i)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429:
                return None
        except Exception:  # noqa
            pass
    return None


def strip(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html or "")).strip()


titles = []
for cat in CATEGORIES:
    r = get({"action": "query", "format": "json", "list": "categorymembers", "cmtitle": cat, "cmlimit": 500,
             "cmtype": "file"})
    titles += [m["title"] for m in r["query"]["categorymembers"]]
for q, n in SEARCHES:
    r = get({"action": "query", "format": "json", "list": "search", "srsearch": "filetype:bitmap " + q, "srnamespace": 6,
             "srlimit": n})
    titles += [m["title"] for m in r["query"]["search"]]
seen, uniq = set(), []
for t in titles:
    if t not in seen:
        seen.add(t)
        uniq.append(t)

rows = []
uniq = uniq[:90]
for i in range(0, len(uniq), 20):
    chunk = uniq[i:i + 20]
    r = get({"action": "query", "format": "json", "titles": "|".join(chunk), "prop": "imageinfo",
             "iiprop": "url|extmetadata|size", "iiurlwidth": 1280})
    for p in r["query"]["pages"].values():
        if "imageinfo" not in p:
            continue
        ii = p["imageinfo"][0]
        md = ii.get("extmetadata", {})
        lic = strip(md.get("LicenseShortName", {}).get("value"))
        if not lic.lower().startswith(OK):
            print("skip licence", p["title"], lic)
            continue
        if ii.get("width", 0) < 640:
            continue
        name = f"roads_{len(rows) + 1:02d}" + os.path.splitext(urllib.parse.urlparse(ii["thumburl"]).path)[1].lower()
        data = fetch(ii["thumburl"])
        if data is None:
            print("failed", p["title"])
            continue
        open(os.path.join(OUT, name), "wb").write(data)
        rows.append((name, p["title"], ii["descriptionurl"], strip(md.get("Artist", {}).get("value"))[:120], lic,
                     strip(md.get("ImageDescription", {}).get("value"))[:160],
                     strip(md.get("DateTimeOriginal", {}).get("value"))[:20]))
        print(name, p["title"], lic, flush=True)

with open(os.path.join(OUT, "SOURCES.md"), "w", encoding="utf-8") as f:
    f.write("# Element 3 (roads) references\n\nWikimedia Commons photos, downloaded as 1280 px previews on 2026-11-25 "
            "by `scripts/03_roads_refs.py`. Reference only (looked at for proportions, structure, materials and details; "
            "never traced, projected or used as textures). Also used: `reference/01_ground/marina_*.jpg` and the element-2 photos of the bridge approaches.\n\n"
            "| File | Commons page | Author | Licence | Date | Description |\n|---|---|---|---|---|---|\n")
    for r in rows:
        f.write("| {} | [{}]({}) | {} | {} | {} | {} |\n".format(r[0], r[1].replace("|", "/"), r[2], r[3].replace("|", "/"),
                                                          r[4], r[6], r[5].replace("|", "/")))
print(len(rows), "files")
