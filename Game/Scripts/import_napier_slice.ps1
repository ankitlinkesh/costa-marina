# Import Napier-Marina slice elements (terrain, roads, bridge, ...) exported by Art\NapierMarina\scripts\slice_export.py into /Game/NapierMarina.
# Export first (from Game\Art\NapierMarina), e.g.:
#   blender.exe -b --factory-startup --python scripts/slice_export.py -- --blend 03_roads --collections RD_Asphalt,... --out export/03_roads
# Usage: .\Game\Scripts\import_napier_slice.ps1 [-Elements 04_terrain,03_roads,02_napier_bridge]   (headless -nullrhi; the editor must be closed)
param([string[]]$Elements = @("04_terrain", "03_roads", "02_napier_bridge"))
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = (Resolve-Path (Join-Path $PSScriptRoot "..\ProjectA.uproject")).Path
$log = Join-Path $PSScriptRoot "..\Saved\Logs\import_napier_slice.log"
$report = Join-Path $PSScriptRoot "..\Saved\Logs\import_napier_slice.json"
if (Test-Path $report) { Remove-Item $report }
$env:PROJECTA_NM_EXPORTS = ($Elements | ForEach-Object { (Resolve-Path (Join-Path $PSScriptRoot "..\Art\NapierMarina\export\$_")).Path }) -join ";"
$env:PROJECTA_REPORT = $report
$script = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath + "\import_napier_slice.py"
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj "-ExecCmds=py $script" -nullrhi -unattended -nosplash -NoSound "-abslog=$log" | Out-Null
Select-String -Path $log -Pattern "\[ProjectANM\]|Traceback" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' }
if (-not (Test-Path $report) -or -not (Get-Content $report -Raw | ConvertFrom-Json).ok) { Write-Error "Napier slice import failed; see $log"; exit 7 }
