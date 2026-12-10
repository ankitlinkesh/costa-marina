# Place the hand-modelled landmarks (Blender FBX) into the imported map. Run after import.ps1. Usage: .\Game\Scripts\landmarks.ps1 [-World chn_mah_proto]
param([string]$World = "chn_mah_proto")
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$proj = (Resolve-Path (Join-Path $PSScriptRoot "..\ProjectA.uproject")).Path
$log = Join-Path $PSScriptRoot "..\Saved\Logs\landmarks_$World.log"
$report = Join-Path $PSScriptRoot "..\Saved\Logs\landmarks_$World.json"
if (Test-Path $report) { Remove-Item $report }
$env:PROJECTA_LANDMARKS = Join-Path $root "Data\Generated\unreal\$World\landmarks\landmark_models.json"
$env:PROJECTA_MODELS = Join-Path $root "Data\Source\landmarks"
$env:PROJECTA_TEX = Join-Path $root "Data\Source\polyhaven"
$env:PROJECTA_REPORT = $report
# Step 1: build the FBX models with the portable Blender (Tools/blender), from the placements the tiler wrote.
$blender = Get-ChildItem (Join-Path $root "Tools/blender") -Recurse -Filter blender.exe -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $blender) { Write-Error "portable Blender not found in Tools/blender (see DATA_SOURCES_AND_LICENSING.md)"; exit 6 }
$blog = & $blender.FullName -b --factory-startup --python (Join-Path $root "Tools/blender_scripts/build_landmarks.py") -- $env:PROJECTA_LANDMARKS $env:PROJECTA_MODELS
$blog | Select-String "LANDMARK_OK|Error|Traceback"
if (($blog | Select-String "LANDMARK_OK").Count -eq 0) { Write-Error "Blender build failed"; exit 6 }
# Step 2: import and place in the editor.
$script = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath + "\place_landmarks.py"
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj "-ExecCmds=py $script" -RenderOffscreen -unattended -nosplash -NoSound "-abslog=$log" | Out-Null
Select-String -Path $log -Pattern "\[ProjectALandmarks\]|Traceback" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' }
if (-not (Test-Path $report) -or -not (Get-Content $report -Raw | ConvertFrom-Json).ok) { Write-Error "landmark placement failed; see $log"; exit 7 }
