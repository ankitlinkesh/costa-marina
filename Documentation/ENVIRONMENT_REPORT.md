# Environment report and Unreal setup

Inspected 2026-11-02 on the development laptop.

## Hardware

| Item | Found | Assessment for the prototype |
|---|---|---|
| OS | Windows 11 Home 10.0.26200 | OK |
| CPU | Intel Core Ultra 9 290HX Plus, 24 cores | Excellent: shader compiles, HLOD and pipeline builds will be fast |
| GPU | NVIDIA GeForce RTX 5070 Laptop, **8 GB VRAM**, driver 591.91 | Fine for Nanite + Lumen at 1080p/1440p with TSR. VRAM is the main limit: watch texture pools and virtual shadow maps |
| iGPU | Intel Graphics | Make sure the editor runs on the NVIDIA GPU (NVIDIA Control Panel or Windows Graphics settings) |
| RAM | 32 GB | Enough for the editor and one region. 64 GB recommended for large World Partition and HLOD builds later |
| Disk | 1 TB NVMe, **116 GB free** (single drive) | **Tight.** UE 5.8 plus derived-data cache plus project will use most of it |

**Verdict:** the laptop can build and run the Chennai–Mahabalipuram prototype. The constraints are disk space (now) and VRAM (later, at Forza-like density).

## Software

| Tool | Found | Action |
|---|---|---|
| Unreal Engine | **5.8.4** (CL 58902052), installed 2026-11-03 at `C:\Program Files\UE_5.8` | Installed by the owner through the Epic Games Launcher. 80 GB disk free afterwards |
| Visual Studio | Build Tools 2026 (18.11), MSVC 14.51, Windows 11 SDK 10.0.26100, .NET Framework 4.8 SDK (added 2026-11-03; UnrealBuildTool needs it) | Builds succeed. UnrealBuildTool warns that 14.51 is newer than its preferred 14.50; no problems seen so far. MSVC **14.50** and an IDE are optional extras |
| Git / Git LFS | 2.55 / 3.7.1 | OK |
| Python | 3.12.10 (system), Miniforge at `C:\AI\Miniforge3` | Pipeline env `projecta-geo` created with **mamba**. `conda env create` crashes on this machine (conda-launchers bug) |
| GDAL / PROJ / GEOS / osmium | via `projecta-geo`: GDAL 3.13.3, PROJ 9.9.0, Shapely 2.2, GeoPandas 1.2, rasterio 1.5.2, osmium-tool 1.19.1 | Installed (isolated env, no system changes) |
| QGIS | Not installed | Optional. Useful for inspecting `.gpkg`/`.tif` by eye. Install the OSGeo4W or standalone build if wanted |
| Blender | Not installed | Needed from the asset sprint onward (free) |
| PostgreSQL/PostGIS | Not installed | Not needed yet. SQLite registry for now |
| Node, CMake, .NET | present | Not needed by UE (it bundles its own .NET) |

## Unreal Engine 5.8 install (owner action)
UE 5.8 is the current release (June 2026). Its release notes list VS 2026 as recommended, VS 2022 17.14+ as the minimum, MSVC 14.50 recommended / 14.38 minimum, and Windows SDK 10.0.26100.

1. Install the Epic Games Launcher, sign in, go to Unreal Engine → Library → add 5.8.
2. Install Options: keep **Core Components** and **Starter Content**. Untick **Editor symbols for debugging** (tens of GB), **Android/iOS/Linux/Mac** targets and Templates you don't need.
3. Install location: `C:\Program Files\UE_5.8` (where the launcher put it) (or a second SSD if you add one).
4. Optional: Visual Studio Installer → Modify Build Tools → Individual components → *MSVC v14.50 build tools (x64/x86)*. For an IDE, install Visual Studio 2026 Community with "Game development with C++", or use Rider.

## Recommended project settings for this laptop

| Setting | Value | Why |
|---|---|---|
| Template | Games → Third Person, **C++**, Desktop, Maximum quality, no Starter Content | Gives the walking character; C++ for core systems |
| Add content | Vehicle template pack (Chaos Vehicles) | Playable car for Day 9 |
| Plugins | Chaos Vehicles, PCG, Water, Geometry Script, Python Editor Script Plugin, Editor Scripting Utilities, Enhanced Input | Import pipeline + roads + ocean |
| Plugins *not* now | Cesium for Unreal | Our tiling and CRS already cover what it would do. Revisit for streaming photogrammetry later |
| Rendering | Nanite on; Lumen GI + reflections, **software ray tracing** first (test hardware RT later); Virtual Shadow Maps on; TSR; Virtual Texturing + Runtime Virtual Texturing on | Best quality per VRAM on 8 GB |
| Texture pool | `r.Streaming.PoolSize=3000` to start | Leaves VRAM headroom on 8 GB |
| Target | 60 fps at 1080p "High", or 1440p with TSR at ~67 % | Laptop GPU budget |
| World | World Partition, Large World Coordinates (default), runtime grid 51,200 cm cells, 2–3 km loading range | Matches L3 cells; tune by profiling |
| Editor | Scalability "High" while editing, "Epic" for screenshots; DDC on the NVMe | Keeps the editor responsive |
| Power | Plugged in, Windows "Best performance", NVIDIA GPU selected | Laptop GPUs throttle on battery |
