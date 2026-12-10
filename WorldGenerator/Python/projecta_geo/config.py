"""Project paths and pipeline-wide constants.

Directory rules (see Documentation/TECHNICAL_ARCHITECTURE.md):
  Data/Source     untouched downloads, never edited (git-ignored)
  Data/Interim    clips and intermediate files, safe to delete (git-ignored)
  Data/Processed  cleaned, classified, tiled data (git-ignored, regeneratable)
  Data/Generated  engine-ready exports (git-ignored, regeneratable)
  India_Master    small, hand-maintained metadata (versioned in git)
"""
from __future__ import annotations

from pathlib import Path

# WorldGenerator/Python/projecta_geo/config.py -> project root is 3 levels up from the package dir
PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parents[2]

INDIA_MASTER = PROJECT_ROOT / "India_Master"
GEO_DB_DIR = INDIA_MASTER / "GeographicDatabase"
DATA_DIR = PROJECT_ROOT / "Data"
SOURCE_DIR = DATA_DIR / "Source"
INTERIM_DIR = DATA_DIR / "Interim"
PROCESSED_DIR = DATA_DIR / "Processed"
GENERATED_DIR = DATA_DIR / "Generated"

REGISTRY_PATH = PROCESSED_DIR / "registry" / "tile_registry.sqlite"

# Master projected CRS for the whole country: WGS 84 / India NSF LCC.
MASTER_CRS = "EPSG:7755"
GEODETIC_CRS = "EPSG:4326"

# Tile sizes in master-CRS metres. Initial processing sizes, not Unreal grid settings.
L1_SIZE_M = 50_000
L2_SIZE_M = 10_000
L3_SIZE_M = 500

# Unreal: 1 unit = 1 cm.
UNREAL_UNITS_PER_METRE = 100.0


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path
