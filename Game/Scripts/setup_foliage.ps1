# Scanned tree species: Blender prepares the Poly Haven models (scan_trees.py), the editor imports them with materials (setup_foliage.py).
# Run before import.ps1; the world importer then uses SM_Scan_<species> in place of the procedural mesh. Usage: .\Game\Scripts\setup_foliage.ps1
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$proj = (Resolve-Path (Join-Path $PSScriptRoot "..\ProjectA.uproject")).Path
$src = Join-Path $root "Data\Source\polyhaven_models"
$out = Join-Path $root "Data\Source\trees\scanned"
if (-not (Test-Path $src)) { Write-Error "missing $src (Poly Haven CC0 models; see DATA_SOURCES_AND_LICENSING.md)"; exit 5 }
$blender = Get-ChildItem (Join-Path $root "Tools/blender") -Recurse -Filter blender.exe -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $blender) { Write-Error "portable Blender not found in Tools/blender"; exit 6 }
$blog = & $blender.FullName -b --factory-startup --python (Join-Path $root "Tools/blender_scripts/trees/scan_trees.py") -- $src (Join-Path $root "Data\Source\trees") $out
$blog | Select-String "SCAN_OK|Error|Traceback"
if (($blog | Select-String "SCAN_OK").Count -eq 0) { Write-Error "Blender scan prep failed"; exit 6 }
$log = Join-Path $PSScriptRoot "..\Saved\Logs\setup_foliage.log"
$report = Join-Path $PSScriptRoot "..\Saved\Logs\setup_foliage.json"
if (Test-Path $report) { Remove-Item $report }
$env:PROJECTA_SCAN_FBX = $out
$env:PROJECTA_SCAN_TEX = $src
$env:PROJECTA_REPORT = $report
$script = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath + "\setup_foliage.py"
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj "-ExecCmds=py $script" -RenderOffscreen -unattended -nosplash -NoSound "-abslog=$log" | Out-Null
Select-String -Path $log -Pattern "\[ProjectAFoliage\]|Traceback" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' }
if (-not (Test-Path $report) -or -not (Get-Content $report -Raw | ConvertFrom-Json).ok) { Write-Error "foliage setup failed; see $log"; exit 7 }
