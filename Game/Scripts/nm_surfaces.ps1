# Step 3 surfaces: apply the CC0 surface sets (Art\NapierMarina\data\cc0_surfaces.json) to the existing Napier-Marina material instances and
# (re)place the road decals (Art\NapierMarina\data\road_decals.json). Prepare the data first (from Game\Art\NapierMarina\scripts):
#   python -I cc0_fetch.py ; python -I road_decals_plan.py
# Usage: .\Game\Scripts\nm_surfaces.ps1 [-Skip cc0|decals]   (headless -nullrhi, one editor at a time; the editor must be closed)
param([string]$Skip = "")
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = (Resolve-Path (Join-Path $PSScriptRoot "..\ProjectA.uproject")).Path
$short = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath
foreach ($s in @(@("cc0", "nm_cc0_apply.py"), @("decals", "nm_road_decals.py"))) {
    if ($Skip -eq $s[0]) { continue }
    $log = Join-Path $PSScriptRoot "..\Saved\Logs\nm_surfaces_$($s[0]).log"
    & "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj "-ExecCmds=py $short\$($s[1])" -nullrhi -unattended -nosplash -NoSound "-abslog=$log" | Out-Null
    Select-String -Path $log -Pattern "\[ProjectANM\]|Traceback|Error:" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' } | Select-Object -Last 30
}
