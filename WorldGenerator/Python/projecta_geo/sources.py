"""Source dataset manifest: hashing, verification and registry bookkeeping."""
from __future__ import annotations

import json
from pathlib import Path

from .config import GEO_DB_DIR, SOURCE_DIR
from .registry import Registry, sha256_file

MANIFEST = GEO_DB_DIR / "datasets.json"


def load_manifest() -> dict:
    with open(MANIFEST, encoding="utf-8") as f:
        return json.load(f)


def dataset_path(dataset_id: str) -> Path:
    return SOURCE_DIR / load_manifest()["datasets"][dataset_id]["path"]


def register_sources(reg: Registry, ids: list[str] | None = None) -> dict[str, str]:
    """Hash each dataset. Fill missing sha256 in the manifest; fail loudly if a recorded hash changed."""
    manifest = load_manifest()
    changed = False
    hashes = {}
    for ds_id, ds in manifest["datasets"].items():
        if ids and ds_id not in ids:
            continue
        path = SOURCE_DIR / ds["path"]
        if not path.exists():
            raise FileNotFoundError(f"{ds_id}: {path} is missing; see DATA_SOURCES_AND_LICENSING.md for the download URL")
        digest = sha256_file(path)
        if ds.get("sha256") is None:
            ds["sha256"] = digest
            changed = True
        elif ds["sha256"] != digest:
            raise RuntimeError(
                f"{ds_id}: file hash {digest} does not match manifest {ds['sha256']}. "
                "The source changed. Record it as a new snapshot instead of overwriting."
            )
        reg.record_dataset(ds_id, path, digest, ds.get("snapshot"), ds.get("licence", "unknown"))
        hashes[ds_id] = digest
    if changed:
        with open(MANIFEST, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
            f.write("\n")
    return hashes
