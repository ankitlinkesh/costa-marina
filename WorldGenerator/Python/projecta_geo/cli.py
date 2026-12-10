"""Command line entry point.

    python -m projecta_geo register-sources
    python -m projecta_geo clip      --world chn_mah_proto
    python -m projecta_geo parse     --world chn_mah_proto
    python -m projecta_geo terrain   --world chn_mah_proto
    python -m projecta_geo tile      --world chn_mah_proto
    python -m projecta_geo zones     --world chn_mah_proto
    python -m projecta_geo vegetation --world chn_mah_proto
    python -m projecta_geo kits      --world chn_mah_proto   (after tile: compound walls and building parts)
    python -m projecta_geo qa        --world chn_mah_proto
    python -m projecta_geo preview   --world chn_mah_proto
    python -m projecta_geo status    --world chn_mah_proto
    python -m projecta_geo all       --world chn_mah_proto

Every stage is deterministic and can be re-run on its own.
"""
from __future__ import annotations

import argparse
import json
import time

from .regions import world_config
from .registry import Registry


def _stage(name):
    print(f"\n== {name} ==", flush=True)
    return time.perf_counter()


def _done(t0):
    print(f"   done in {time.perf_counter() - t0:.1f}s", flush=True)


def cmd_register_sources(args, reg):
    from .sources import register_sources
    t0 = _stage("register-sources")
    for ds, h in register_sources(reg).items():
        print(f"   {ds}: sha256 {h[:16]}...")
    _done(t0)


def cmd_clip(args, reg):
    from .osm_extract import clip_world, file_info
    cfg = world_config(args.world)
    t0 = _stage(f"clip {cfg['id']}")
    out = clip_world(cfg, overwrite=args.force)
    print(f"   {out} ({out.stat().st_size / 1e6:.1f} MB)")
    for line in file_info(out).splitlines():
        if any(k in line for k in ("Number of nodes", "Number of ways", "Number of relations", "Bounding")):
            print("  ", line.strip())
    _done(t0)


def cmd_parse(args, reg):
    from .osm_parse import parse_world
    cfg = world_config(args.world)
    t0 = _stage(f"parse {cfg['id']}")
    out, counts = parse_world(cfg)
    print(f"   {out}")
    for k, v in counts.items():
        print(f"   {k:16s} {v}")
    _done(t0)


def cmd_compose(args, reg):
    from .compose import compose_world
    t0 = _stage(f"compose {args.world}")
    info = compose_world(args.world)
    print(json.dumps(info, indent=2))
    _done(t0)


def cmd_terrain(args, reg):
    from .terrain import build_terrain
    cfg = world_config(args.world)
    t0 = _stage(f"terrain {cfg['id']}")
    info = build_terrain(cfg)
    print(json.dumps(info, indent=2))
    _done(t0)


def cmd_landcover(args, reg):
    from .landcover import build_landcover
    cfg = world_config(args.world)
    t0 = _stage(f"landcover {cfg['id']}")
    info = build_landcover(cfg)
    print(json.dumps(info, indent=2))
    _done(t0)


def cmd_zones(args, reg):
    from .zones import build_zones
    cfg = world_config(args.world)
    t0 = _stage(f"zones {cfg['id']}")
    info = build_zones(cfg)
    print(json.dumps(info, indent=2))
    _done(t0)


def cmd_vegetation(args, reg):
    from .vegetation import build_vegetation
    cfg = world_config(args.world)
    t0 = _stage(f"vegetation {cfg['id']}")
    info = build_vegetation(cfg)
    print(json.dumps(info, indent=2))
    _done(t0)


def cmd_tile(args, reg):
    from .tiler import tile_world
    cfg = world_config(args.world)
    t0 = _stage(f"tile {cfg['id']}")
    summary = tile_world(cfg, reg)
    print(json.dumps(summary, indent=2))
    _done(t0)


def cmd_kits(args, reg):
    """Compound walls, gates and building parts per tile (kit_placement.py), from the tile JSON on disk; honours PROJECTA_ONLY_TILES."""
    from .kit_placement import build_kits
    cfg = world_config(args.world)
    t0 = _stage(f"kits {cfg['id']}")
    print(json.dumps(build_kits(cfg), indent=2))
    _done(t0)


def cmd_qa(args, reg):
    from .qa import run_qa
    cfg = world_config(args.world)
    t0 = _stage(f"qa {cfg['id']}")
    report = run_qa(cfg, reg)
    print(json.dumps(report["summary"], indent=2))
    _done(t0)
    return 0 if report["summary"]["overall"] != "failed" else 1


def cmd_preview(args, reg):
    from .preview import render_preview
    cfg = world_config(args.world)
    t0 = _stage(f"preview {cfg['id']}")
    print("  ", render_preview(cfg))
    _done(t0)


def cmd_status(args, reg):
    rows = reg.tiles(args.world)
    print(f"{'tile_id':22s} {'alias':16s} {'proc':10s} {'assets':10s} {'qa':10s} ver  roads  bldgs")
    for r in rows:
        c = json.loads(r["feature_counts"])
        print(f"{r['tile_id']:22s} {str(r['alias']):16s} {r['processing_status']:10s} {r['asset_status']:10s} "
              f"{r['qa_status']:10s} {r['version']:3d} {c.get('road_segments', 0):6d} {c.get('buildings', 0):6d}")


def cmd_all(args, reg):
    cmd_register_sources(args, reg)
    if "compose" in world_config(args.world):
        cmd_compose(args, reg)          # built from another world's processed data (compose.py)
    else:
        cmd_clip(args, reg)
        cmd_parse(args, reg)
    cmd_terrain(args, reg)
    cmd_landcover(args, reg)
    cmd_zones(args, reg)
    cmd_terrain(args, reg)   # again: designed-area relief needs the zones raster
    cmd_tile(args, reg)
    cmd_kits(args, reg)
    cmd_vegetation(args, reg)
    rc = cmd_qa(args, reg)
    cmd_preview(args, reg)
    return rc


COMMANDS = {
    "register-sources": cmd_register_sources, "clip": cmd_clip, "parse": cmd_parse, "compose": cmd_compose,
    "terrain": cmd_terrain, "landcover": cmd_landcover, "zones": cmd_zones, "vegetation": cmd_vegetation, "tile": cmd_tile, "kits": cmd_kits, "qa": cmd_qa, "preview": cmd_preview,
    "status": cmd_status, "all": cmd_all,
}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="projecta_geo", description="Project A geographic pipeline")
    p.add_argument("command", choices=sorted(COMMANDS))
    p.add_argument("--world", default="chn_mah_proto")
    p.add_argument("--force", action="store_true", help="redo the stage even if its output exists")
    args = p.parse_args(argv)
    reg = Registry()
    try:
        return COMMANDS[args.command](args, reg) or 0
    finally:
        reg.close()
