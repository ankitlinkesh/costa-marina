# Run Project A automation tests headless. Usage: .\Game\Scripts\test.ps1 [-Filter ProjectA]
param([string]$Filter = "ProjectA")
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = Join-Path $PSScriptRoot "..\ProjectA.uproject" | Resolve-Path
$log = Join-Path $PSScriptRoot "..\Saved\Logs\automation.log"
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj -ExecCmds="Automation RunTests $Filter; Quit" -unattended -nopause -nullrhi -nosplash -NoSound -abslog="$log" | Out-Null
$results = Select-String -Path $log -Pattern "Test Completed\. Result=\{(\w+)\}.*Path=\{([^}]+)\}"
$results | ForEach-Object { "{0,-8} {1}" -f $_.Matches[0].Groups[1].Value, $_.Matches[0].Groups[2].Value }
$failed = @($results | Where-Object { $_.Matches[0].Groups[1].Value -ne "Success" }).Count
if (-not $results) { Write-Error "no tests ran; see $log"; exit 2 }
exit [int]($failed -gt 0)
