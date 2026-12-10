# Live lighting tuning: shoot several environment variants in one editor session (no re-import).
# Usage: .\Game\Scripts\tune.ps1 -Tune tune.json     (see tune_env.py for the JSON format)
param([Parameter(Mandatory)][string]$Tune)
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = Join-Path $PSScriptRoot "..\ProjectA.uproject" | Resolve-Path
$log = Join-Path $PSScriptRoot "..\Saved\Logs\tune.log"
$env:PROJECTA_TUNE = (Resolve-Path $Tune).Path
# The editor's "py" console command splits on spaces; use the 8.3 short path.
$script = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath + "\tune_env.py"
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj "-ExecCmds=py $script" -unattended -nosplash -NoSound "-abslog=$log" | Out-Null
Select-String -Path $log -Pattern "\[ProjectATune\]|Error: .*Python|Traceback" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' }
exit $LASTEXITCODE
