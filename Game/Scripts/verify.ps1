# Open the imported map in the editor (real rendering), check terrain heights, optionally take screenshots.
# Usage: .\Game\Scripts\verify.ps1 -Expect expect.json -Report report.json [-Shot name -Cams cams.json] [-Offscreen]
param([Parameter(Mandatory)][string]$Expect, [Parameter(Mandatory)][string]$Report, [string]$Shot = "", [string]$Cams = "", [switch]$Offscreen, [string]$Map = "")
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = Join-Path $PSScriptRoot "..\ProjectA.uproject" | Resolve-Path
$log = Join-Path $PSScriptRoot "..\Saved\Logs\verify.log"
$env:PROJECTA_EXPECT = (Resolve-Path $Expect).Path
$env:PROJECTA_REPORT = $Report
$env:PROJECTA_SHOT = $Shot
$env:PROJECTA_CAM = if ($Cams) { Get-Content $Cams -Raw } else { "[]" }
$script = (Join-Path $PSScriptRoot "verify_world.py" | Resolve-Path).Path
# The editor's "py" console command splits on spaces; use the 8.3 short path.
$script = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath + "\verify_world.py"
$extra = @(); if ($Offscreen) { $extra += "-RenderOffscreen" }
$mapArg = @(); if ($Map) { $mapArg += $Map }   # -Map /Game/...: another level than the startup map
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj @mapArg "-ExecCmds=py $script" -unattended -nosplash -NoSound "-abslog=$log" @extra | Out-Null
$code = $LASTEXITCODE
Select-String -Path $log -Pattern "\[ProjectAVerify\]|Error: .*Python|Traceback" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' }
exit $code
