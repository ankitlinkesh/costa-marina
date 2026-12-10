# Patch the HLSL of an imported generated material in place (no world re-import). Usage:
#   .\Game\Scripts\patch_material.ps1 -Material /Game/Generated/Materials/M_Building -Patch pairs.json
param([Parameter(Mandatory)][string]$Material, [Parameter(Mandatory)][string]$Patch)
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = (Resolve-Path (Join-Path $PSScriptRoot "..\ProjectA.uproject")).Path
$log = Join-Path $PSScriptRoot "..\Saved\Logs\patch_material.log"
$report = Join-Path $PSScriptRoot "..\Saved\Logs\patch_material.json"
if (Test-Path $report) { Remove-Item $report }
$env:PROJECTA_MATERIAL = $Material
$env:PROJECTA_PATCH = (Resolve-Path $Patch).Path
$env:PROJECTA_REPORT = $report
$script = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath + "\patch_building_material.py"
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj "-ExecCmds=py $script" -RenderOffscreen -unattended -nosplash -NoSound "-abslog=$log" | Out-Null
Select-String -Path $log -Pattern "\[ProjectAPatch\]|Traceback" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' }
if (-not (Test-Path $report) -or -not (Get-Content $report -Raw | ConvertFrom-Json).ok) { Write-Error "material patch failed; see $log"; exit 7 }
