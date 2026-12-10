# Import the Napier-Marina element 5 landmark export (Blender FBX + baked textures) into /Game/NapierMarina and place it in L_NapierMarina.
# Export first: Tools\blender\...\blender.exe -b --factory-startup Game\Art\NapierMarina\blend\05_landmarks.blend --python Game\Art\NapierMarina\scripts\05_landmarks_export.py
# Usage: .\Game\Scripts\import_napier_landmarks.ps1
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = (Resolve-Path (Join-Path $PSScriptRoot "..\ProjectA.uproject")).Path
$log = Join-Path $PSScriptRoot "..\Saved\Logs\import_napier_landmarks.log"
$report = Join-Path $PSScriptRoot "..\Saved\Logs\import_napier_landmarks.json"
if (Test-Path $report) { Remove-Item $report }
$env:PROJECTA_NM_EXPORT = (Resolve-Path (Join-Path $PSScriptRoot "..\Art\NapierMarina\export\05_landmarks")).Path
$env:PROJECTA_REPORT = $report
$script = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath + "\import_napier_landmarks.py"
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj "-ExecCmds=py $script" -nullrhi -unattended -nosplash -NoSound "-abslog=$log" | Out-Null
Select-String -Path $log -Pattern "\[ProjectANM\]|Traceback" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' }
if (-not (Test-Path $report) -or -not (Get-Content $report -Raw | ConvertFrom-Json).ok) { Write-Error "Napier landmarks import failed; see $log"; exit 7 }
