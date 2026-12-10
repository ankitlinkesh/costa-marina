"""SQLite tile registry.

One row per tile. Tracks what data a tile has, how far it has been processed,
QA results, a version counter and the input fingerprint used to build it.

A tile is *outdated* when the fingerprint of its current inputs (source dataset
hashes + pipeline version) differs from the fingerprint stored when it was last
built. Only outdated or missing tiles need regenerating.

SQLite is used for the prototype because it needs no server. The schema maps
directly onto a PostGIS table when the project moves to PostgreSQL (see
TECHNICAL_ARCHITECTURE.md, "Registry").
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import PIPELINE_VERSION
from .config import MASTER_CRS, REGISTRY_PATH, ensure_dir
from .crs import master_to_geodetic
from .tiles import TileKey

STATUSES = ("missing", "pending", "processed", "failed")
QA_STATUSES = ("unchecked", "passed", "warnings", "failed")

SCHEMA = """
CREATE TABLE IF NOT EXISTS tiles (
    tile_id            TEXT PRIMARY KEY,
    level              INTEGER NOT NULL,
    col                INTEGER NOT NULL,
    row                INTEGER NOT NULL,
    alias              TEXT,
    region             TEXT,
    state              TEXT,
    world              TEXT,
    crs                TEXT NOT NULL,
    min_e REAL NOT NULL, min_n REAL NOT NULL, max_e REAL NOT NULL, max_n REAL NOT NULL,
    min_lon REAL NOT NULL, min_lat REAL NOT NULL, max_lon REAL NOT NULL, max_lat REAL NOT NULL,
    data_availability  TEXT NOT NULL DEFAULT '{}',
    processing_status  TEXT NOT NULL DEFAULT 'missing',
    asset_status       TEXT NOT NULL DEFAULT 'missing',
    qa_status          TEXT NOT NULL DEFAULT 'unchecked',
    qa_summary         TEXT NOT NULL DEFAULT '{}',
    version            INTEGER NOT NULL DEFAULT 0,
    input_fingerprint  TEXT,
    pipeline_version   TEXT,
    dependencies       TEXT NOT NULL DEFAULT '[]',
    feature_counts     TEXT NOT NULL DEFAULT '{}',
    updated_at         TEXT
);
CREATE INDEX IF NOT EXISTS tiles_world ON tiles(world);
CREATE TABLE IF NOT EXISTS datasets (
    dataset_id   TEXT PRIMARY KEY,
    path         TEXT NOT NULL,
    sha256       TEXT NOT NULL,
    snapshot     TEXT,
    licence      TEXT,
    recorded_at  TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def fingerprint(dataset_hashes: dict[str, str], extra: dict | None = None) -> str:
    payload = {"pipeline": PIPELINE_VERSION, "datasets": dict(sorted(dataset_hashes.items())), "extra": extra or {}}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]


class Registry:
    def __init__(self, path: Path = REGISTRY_PATH):
        self.path = Path(path)
        ensure_dir(self.path.parent)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self):
        self.conn.close()

    @contextmanager
    def tx(self):
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    # ---- datasets -------------------------------------------------------
    def record_dataset(self, dataset_id: str, path: Path, sha256: str, snapshot: str | None, licence: str):
        with self.tx() as c:
            c.execute(
                "INSERT INTO datasets VALUES (?,?,?,?,?,?) ON CONFLICT(dataset_id) DO UPDATE SET "
                "path=excluded.path, sha256=excluded.sha256, snapshot=excluded.snapshot, "
                "licence=excluded.licence, recorded_at=excluded.recorded_at",
                (dataset_id, str(path), sha256, snapshot, licence, _now()),
            )

    def dataset_hashes(self, ids: list[str]) -> dict[str, str]:
        rows = self.conn.execute(
            f"SELECT dataset_id, sha256 FROM datasets WHERE dataset_id IN ({','.join('?' * len(ids))})", ids
        ).fetchall()
        return {r["dataset_id"]: r["sha256"] for r in rows}

    # ---- tiles ----------------------------------------------------------
    def ensure_tile(self, tile: TileKey, *, world: str, alias: str | None, region: str | None, state: str | None):
        min_e, min_n, max_e, max_n = tile.bounds
        lon0, lat0 = master_to_geodetic(min_e, min_n)
        lon1, lat1 = master_to_geodetic(max_e, max_n)
        deps = [n.id for n in tile.neighbours().values()]
        with self.tx() as c:
            c.execute(
                "INSERT INTO tiles (tile_id, level, col, row, alias, region, state, world, crs, "
                "min_e, min_n, max_e, max_n, min_lon, min_lat, max_lon, max_lat, dependencies, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(tile_id) DO UPDATE SET alias=excluded.alias, region=excluded.region, "
                "state=excluded.state, world=excluded.world",
                (tile.id, tile.level, tile.col, tile.row, alias, region, state, world, MASTER_CRS,
                 min_e, min_n, max_e, max_n, min(lon0, lon1), min(lat0, lat1), max(lon0, lon1), max(lat0, lat1),
                 json.dumps(deps), _now()),
            )

    def mark_processed(self, tile_id: str, *, input_fingerprint: str, availability: dict, counts: dict,
                       asset_status: str, extra_deps: list[str]):
        row = self.get(tile_id)
        deps = sorted(set(json.loads(row["dependencies"])) | set(extra_deps))
        new_version = row["version"] + (0 if row["input_fingerprint"] == input_fingerprint else 1)
        with self.tx() as c:
            c.execute(
                "UPDATE tiles SET processing_status='processed', asset_status=?, data_availability=?, "
                "feature_counts=?, input_fingerprint=?, pipeline_version=?, version=?, dependencies=?, "
                "qa_status='unchecked', updated_at=? WHERE tile_id=?",
                (asset_status, json.dumps(availability, sort_keys=True), json.dumps(counts, sort_keys=True),
                 input_fingerprint, PIPELINE_VERSION, new_version, json.dumps(deps), _now(), tile_id),
            )

    def set_qa(self, tile_id: str, status: str, summary: dict):
        if status not in QA_STATUSES:
            raise ValueError(status)
        with self.tx() as c:
            c.execute("UPDATE tiles SET qa_status=?, qa_summary=?, updated_at=? WHERE tile_id=?",
                      (status, json.dumps(summary, sort_keys=True), _now(), tile_id))

    def get(self, tile_id: str) -> sqlite3.Row:
        row = self.conn.execute("SELECT * FROM tiles WHERE tile_id=?", (tile_id,)).fetchone()
        if row is None:
            raise KeyError(tile_id)
        return row

    def tiles(self, world: str | None = None) -> list[sqlite3.Row]:
        if world:
            return self.conn.execute("SELECT * FROM tiles WHERE world=? ORDER BY row DESC, col", (world,)).fetchall()
        return self.conn.execute("SELECT * FROM tiles ORDER BY world, row DESC, col").fetchall()

    def stale_or_missing(self, world: str, current_fingerprint: str) -> list[str]:
        """Tiles in `world` that were never processed or were built from different inputs."""
        return [
            r["tile_id"] for r in self.tiles(world)
            if r["processing_status"] != "processed" or r["input_fingerprint"] != current_fingerprint
        ]
