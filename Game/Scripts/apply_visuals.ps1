# Apply the current road/building shader code and the post-process grade to the imported world in place (no re-import).
# Usage: .\Game\Scripts\apply_visuals.ps1
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = (Resolve-Path (Join-Path $PSScriptRoot "..\ProjectA.uproject")).Path
$log = Join-Path $PSScriptRoot "..\Saved\Logs\apply_visuals.log"
$report = Join-Path $PSScriptRoot "..\Saved\Logs\apply_visuals.json"
if (Test-Path $report) { Remove-Item $report }
$env:PROJECTA_MATCODE = (Resolve-Path (Join-Path $PSScriptRoot "..\Source\ProjectAEditor\Private\ProjectAMaterialCode.h")).Path
$env:PROJECTA_REPORT = $report
$script = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath + "\apply_visuals.py"
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj "-ExecCmds=py $script" -RenderOffscreen -unattended -nosplash -NoSound "-abslog=$log" | Out-Null
Select-String -Path $log -Pattern "\[ProjectAVisuals\]|Traceback" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' }
if (-not (Test-Path $report) -or -not (Get-Content $report -Raw | ConvertFrom-Json).ok) { Write-Error "apply_visuals failed; see $log"; exit 7 }
