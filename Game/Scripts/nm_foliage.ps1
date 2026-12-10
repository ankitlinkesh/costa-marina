# Step 4 foliage: wind sway on the foliage props + grass on the lawns (nm_foliage.py). Prepare the data first:
#   (Game\Art\NapierMarina\scripts) C:\AI\Miniforge3\envs\projecta-geo\python.exe -I grass_plan.py
#   Tools\blender\blender-5.3.0-windows-x64\blender.exe --background --factory-startup --python Game\Art\NapierMarina\scripts\grass_clump.py
# Usage: .\Game\Scripts\nm_foliage.ps1   (headless -nullrhi, one editor at a time; the editor must be closed)
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = (Resolve-Path (Join-Path $PSScriptRoot "..\ProjectA.uproject")).Path
$short = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath
$log = Join-Path $PSScriptRoot "..\Saved\Logs\nm_foliage.log"
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj "-ExecCmds=py $short\nm_foliage.py" -nullrhi -unattended -nosplash -NoSound "-abslog=$log" | Out-Null
Select-String -Path $log -Pattern "\[ProjectANM\]|Traceback|Error:" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' } | Select-Object -Last 40
