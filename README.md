# Costa Marina

**The best open-source Chennai driving sim.**

Costa Marina is an open-world driving game set in real Chennai, built in Unreal Engine 5.8 from OpenStreetMap data.
The first playable area is the Napier Bridge to Marina Beach slice: real roads and landmarks, hand-designed look, day/night cycle, wind and grass.

![Napier Bridge at 11:00](docs/media/napier_bridge_day.jpg)

## Screenshots

| | |
|---|---|
| ![Marina promenade](docs/media/marina_promenade.jpg) Marina promenade | ![Street by the War Memorial](docs/media/war_memorial_street.jpg) Street by the War Memorial |
| ![Grass on the Sivananda Salai lawn](docs/media/sivananda_lawn_grass.jpg) Sivananda Salai lawn | ![Marina Beach](docs/media/marina_beach.jpg) Marina Beach |
| ![Shops by day](docs/media/shops_day.jpg) Shops, 11:00 | ![Shops at night](docs/media/shops_night.jpg) Shops, 20:00 |
| ![Napier Bridge at night](docs/media/napier_bridge_night.jpg) Napier Bridge, 20:00 | |

All screenshots are in-engine captures from Unreal Engine 5.8 (Lumen, Nanite).
> Internal code and the Unreal project still use the working name `ProjectA` (`Game/ProjectA.uproject`).

## What this repository contains

- Source: Unreal C++ (`Game/Source`), the geographic pipeline (`WorldGenerator/Python`), Blender export scripts (`Game/Art/NapierMarina/scripts`, `Tools/blender_scripts`) and the Unreal import scripts (`Game/Scripts`).
- Small data: slice manifests, plans and configs.
- Not included: cooked Unreal assets (`Game/Content`, about 18 GB), `.blend` files, raw map downloads and third-party tools. Rebuild them with the scripts; see `DEVELOPMENT_STATUS.md` and `TECHNICAL_ARCHITECTURE.md`.

## Licence and credits

- Code: MIT, see [LICENSE](LICENSE).
- Map data: © OpenStreetMap contributors, ODbL 1.0; Overture Maps Foundation. Terrain: Copernicus DEM GLO-30.
- Textures: CC0 from Poly Haven and ambientCG.
- Full list: [DATA_SOURCES_AND_LICENSING.md](DATA_SOURCES_AND_LICENSING.md).

## Repository layout

| Folder | What lives there |
|---|---|
| `Game/` | Unreal Engine 5.8 project (`ProjectA.uproject`). Build with `Game/Scripts/build.ps1`; test with `Game/Scripts/test.ps1`. |
| `India_Master/GeographicDatabase/` | Small, versioned metadata: master CRS, states, regions, worlds, dataset manifest with hashes |
| `India_Master/{StateBoundaries,Districts,NationalHighways,Elevation,GeographicTiles}/` | Reserved for India-wide layers (not started) |
| `Regions/<Region>/` | Region-specific rules, art kits and overrides (placeholders) |
| `WorldGenerator/Python/` | The geographic pipeline (`projecta_geo` package, `pa.ps1` runner, `environment.yml`) |
| `WorldGenerator/{Roads,Terrain,Buildings,Vegetation,TileProcessor}/` | Reserved for stage-specific configs and engine-side generators |
| `Vehicles/ Characters/ TrafficAI/ Missions/ Multiplayer/ Backend/` | Reserved for gameplay systems (not started) |
| `Tests/python/` | Automated tests for the pipeline |
| `Documentation/` | Architecture notes, art direction, environment report, QA reports |
| `Data/` *(git-ignored)* | `Source/` raw downloads, `Interim/` clips, `Processed/` cleaned and tiled data, `Generated/` engine-ready exports |

## Quick start (geographic pipeline)

```powershell
# one-time: create the conda environment (uses mamba; conda 26.9's launcher plugin is broken on this machine)
$env:MAMBA_ROOT_PREFIX = "C:\AI\Miniforge3"
C:\AI\Miniforge3\Library\bin\mamba.exe env create -f WorldGenerator\Python\environment.yml

# source data (see DATA_SOURCES_AND_LICENSING.md for URLs) goes under Data\Source\ as listed in
# India_Master\GeographicDatabase\datasets.json; hashes are checked on every run

cd WorldGenerator\Python
.\pa.ps1 all --world chn_mah_proto   # register-sources, clip, parse, terrain, tile, qa, preview  (~2.5 min)
.\pa.ps1 status                      # tile registry
.\pa.ps1 test                        # 38 tests
```

Outputs:
- `Data/Generated/unreal/chn_mah_proto/world.json` – origin, tile list, spawn/destination
- `Data/Generated/unreal/chn_mah_proto/tiles/<tile_id>.json` – roads, buildings, water, land cover, POIs in Unreal cm
- `Data/Generated/unreal/chn_mah_proto/heightmaps/` – 16-bit seamless heightmaps + placement JSON
- `Data/Generated/previews/chn_mah_proto.png` – visual QA map
- `Documentation/QA/chn_mah_proto.md` – QA report

## Key documents
- [TECHNICAL_ARCHITECTURE.md](TECHNICAL_ARCHITECTURE.md)
- [DATA_SOURCES_AND_LICENSING.md](DATA_SOURCES_AND_LICENSING.md)
- [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md)
- [CHANGELOG.md](CHANGELOG.md)
- [Documentation/ENVIRONMENT_REPORT.md](Documentation/ENVIRONMENT_REPORT.md) – hardware, installs, Unreal settings
- [Documentation/ART_DIRECTION.md](Documentation/ART_DIRECTION.md) – visual target from the reference images
