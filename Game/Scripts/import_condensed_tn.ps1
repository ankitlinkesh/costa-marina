# Import the condensed Tamil Nadu map (stage 1: terrain, coast, river, roads, trails) into /Game/CondensedTN/L_CondensedTN.
# First: tn_terrain.py, then tn_export.py (Game\Art\CondensedTN\scripts).  Usage: .\Game\Scripts\import_condensed_tn.ps1   (no GPU; close the editor)
param([string]$Fbx = (Join-Path $PSScriptRoot "..\..\Data\Interim\condensed_tn_fbx"))
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = (Resolve-Path (Join-Path $PSScriptRoot "..\ProjectA.uproject")).Path
$log = Join-Path $PSScriptRoot "..\Saved\Logs\import_condensed_tn.log"
$report = Join-Path $PSScriptRoot "..\Saved\Logs\import_condensed_tn.json"
if (Test-Path $report) { Remove-Item $report }
$env:PROJECTA_TN_FBX = (Resolve-Path $Fbx).Path
$env:PROJECTA_REPORT = $report
$script = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath + "\import_condensed_tn.py"
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj "-ExecCmds=py $script" -nullrhi -unattended -nosplash -NoSound "-abslog=$log" | Out-Null
Select-String -Path $log -Pattern "\[ProjectATN\]|Traceback" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' }
if (-not (Test-Path $report) -or -not (Get-Content $report -Raw | ConvertFrom-Json).ok) { Write-Error "Condensed TN import failed; see $log"; exit 7 }
