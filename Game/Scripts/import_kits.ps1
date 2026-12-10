# Import the compound-wall and building-parts kits (Game/Art) as static meshes and PBR materials under /Game/Art.
# Run once, and again whenever a kit FBX or texture changes; then import.ps1 with the `kits` part places them.
# Usage: .\Game\Scripts\import_kits.ps1
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = (Resolve-Path (Join-Path $PSScriptRoot "..\ProjectA.uproject")).Path
$log = Join-Path $PSScriptRoot "..\Saved\Logs\import_kits.log"
$report = Join-Path $PSScriptRoot "..\Saved\Logs\import_kits.json"
if (Test-Path $report) { Remove-Item $report }
$env:PROJECTA_ART = (Resolve-Path (Join-Path $PSScriptRoot "..\Art")).Path
$env:PROJECTA_REPORT = $report
$script = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath + "\import_kits.py"
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj -run=pythonscript "-script=$script" -unattended -nosplash -NoSound -nullrhi "-abslog=$log" | Out-Null
Select-String -Path $log -Pattern "\[ProjectAKits\]|Traceback|Error:" | Select-Object -Last 30 | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' }
if (-not (Test-Path $report) -or -not (Get-Content $report -Raw | ConvertFrom-Json).ok) { Write-Error "kit import failed; see $log"; exit 7 }
Write-Host "kits imported: $((Get-Content $report -Raw | ConvertFrom-Json).meshes) meshes"
