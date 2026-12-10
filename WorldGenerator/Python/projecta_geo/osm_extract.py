"""Clip a large OSM extract to a world's bounding box with osmium-tool.

Uses the `complete_ways` strategy so ways crossing the bbox edge keep all their
nodes. Tile clipping later cuts them exactly on tile borders, which is what
makes the seams line up.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .config import INTERIM_DIR, ensure_dir
from .regions import world_extract_bbox_lonlat
from .sources import dataset_path


def osmium_exe() -> str:
    exe = shutil.which("osmium")
    if not exe:
        raise RuntimeError("osmium-tool not found; run inside the projecta-geo environment")
    # osmium compares its own argv[0] name case-sensitively; shutil.which on Windows
    # returns PATHEXT casing ("osmium.EXE"), which osmium then rejects as a command.
    p = Path(exe)
    return str(p.with_name(p.stem + p.suffix.lower()))


def clip_world(cfg: dict, overwrite: bool = False) -> Path:
    src = dataset_path(cfg["osm_source"])
    out = ensure_dir(INTERIM_DIR / "osm") / f"{cfg['id']}.osm.pbf"
    if out.exists() and not overwrite:
        return out
    lo0, la0, lo1, la1 = (round(v, 5) for v in world_extract_bbox_lonlat(cfg))
    cmd = [
        osmium_exe(), "extract",
        "--bbox", f"{lo0},{la0},{lo1},{la1}",
        "--strategy", "complete_ways",
        "--set-bounds", "--overwrite",
        "-o", str(out), str(src),
    ]
    subprocess.run(cmd, check=True)
    return out


def file_info(path: Path) -> str:
    return subprocess.run([osmium_exe(), "fileinfo", "-e", str(path)], check=True,
                          capture_output=True, text=True).stdout
