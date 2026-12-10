# Import a generated world into Unreal (regenerates /Game/Generated). Usage: .\Game\Scripts\import.ps1 [-World chn_mah_proto] [-Tiles all]
param([string]$World = "chn_mah_proto", [string]$Tiles = "all", [string]$Parts = "env,terrain,roads,buildings,water,vegetation", [string]$ResumeFrom = "")
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = Join-Path $PSScriptRoot "..\ProjectA.uproject" | Resolve-Path
$log = Join-Path $PSScriptRoot "..\Saved\Logs\import_$World.log"
# Clear derived content before the editor starts, so its asset registry never sees stale packages.
if (-not $ResumeFrom) {
foreach ($sub in "Generated", "__ExternalActors__\Generated", "__ExternalObjects__\Generated") {
    $d = Join-Path $PSScriptRoot "..\Content\$sub"
    if (Test-Path $d) { Remove-Item -Recurse -Force $d }
}
# The cached asset registry would still list the deleted packages; drop it (rebuilt on startup).
foreach ($c in "CachedAssetRegistry", "CachedAssetRegistryDiscovery.bin") {
    $d = Join-Path $PSScriptRoot "..\Intermediate\$c"
    if (Test-Path $d) { Remove-Item -Recurse -Force $d }
}
}
# One editor process per tile: an editor keeps every mesh it built loaded, and one process for all 21 tiles grew past 100 GB.
# The first run creates the map, terrain, materials and the first tile; each later run (-Append) opens the map and adds one tile.
if ($Tiles -eq "all") {
    $wj = Join-Path $PSScriptRoot "..\..\Data\Generated\unreal\$World\world.json"
    $TileList = @((Get-Content $wj -Raw | ConvertFrom-Json).tiles | ForEach-Object { $_.tile_id })
} else { $TileList = @($Tiles -split ",") }
$tileParts = (($Parts -split ",") | Where-Object { $_ -notin @("env", "terrain") }) -join ","
# -ResumeFrom <tile id>: keep what earlier runs saved and append from that tile on (after an interrupted run)
$first = 0
if ($ResumeFrom) { $first = [Array]::IndexOf($TileList, $ResumeFrom); if ($first -lt 0) { Write-Output "unknown tile $ResumeFrom"; exit 2 } }
for ($i = $first; $i -lt $TileList.Count; $i++) {
    $t = $TileList[$i]
    $ueArgs = @($proj, "-run=ProjectAImportWorld", "-World=$World", "-Tiles=$t", "-nullrhi", "-unattended", "-nosplash", "-NoSound", "-abslog=$log")
    if ($i -eq 0 -and -not $ResumeFrom) { $ueArgs += "-Parts=$Parts" } else { $ueArgs += @("-Parts=$tileParts", "-Append") }
    & "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" @ueArgs | Out-Null
    $code = $LASTEXITCODE
    Select-String -Path $log -Pattern "LogProjectAImport" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' } | Select-String -Pattern "$t saved|Error|complete|spawn|terrain"
    if ($code -ne 0) { Write-Output "tile $t failed ($code)"; exit $code }
}

# Step 2 (needs the GPU): merge the landscape edit layers so the rendered heightmap matches the data, then save.
if ($Parts -match "terrain") {
    $flog = Join-Path $PSScriptRoot "..\Saved\Logs\finalize_$World.log"
    $report = Join-Path $PSScriptRoot "..\Saved\Logs\finalize_$World.json"
    if (Test-Path $report) { Remove-Item $report }
    $env:PROJECTA_REPORT = $report
    # The editor's "py" command splits on spaces; use the 8.3 short folder path.
    $script = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath + "\finalize_landscape.py"
    & "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj "-ExecCmds=py $script" -RenderOffscreen -unattended -nosplash -NoSound "-abslog=$flog" | Out-Null
    Select-String -Path $flog -Pattern "\[ProjectAFinalize\]" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' }
    if (-not (Test-Path $report) -or -not (Get-Content $report -Raw | ConvertFrom-Json).ok) {
        Write-Error "landscape finalize failed; see $flog"
        exit 7
    }
}
exit 0
