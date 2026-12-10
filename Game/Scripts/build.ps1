# Compile the ProjectA editor target (UE 5.8). Usage: .\Game\Scripts\build.ps1 [-Config Development]
param([string]$Config = "Development")
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = Join-Path $PSScriptRoot "..\ProjectA.uproject" | Resolve-Path
& "$UE\Engine\Build\BatchFiles\Build.bat" ProjectAEditor Win64 $Config "-Project=$proj" -WaitMutex -NoHotReloadFromIDE
exit $LASTEXITCODE
