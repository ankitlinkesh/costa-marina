# Build and import Project A's drivable car. Step 1: Blender prepares the model (logos out, rig, wheels); step 2: the editor imports it,
# fixes orientation, sets materials and builds the chassis physics. Usage: .\Game\Scripts\setup_car.ps1
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$proj = (Resolve-Path (Join-Path $PSScriptRoot "..\ProjectA.uproject")).Path
$src = Join-Path $root "Data\Source\vehicles\carconcept\CarConcept.glb"
$out = Join-Path $root "Data\Source\vehicles\car01"
if (-not (Test-Path $src)) { Write-Error "missing $src (Khronos glTF-Sample-Assets CarConcept.glb, CC BY 4.0; see DATA_SOURCES_AND_LICENSING.md)"; exit 5 }
$blender = Get-ChildItem (Join-Path $root "Tools/blender") -Recurse -Filter blender.exe -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $blender) { Write-Error "portable Blender not found in Tools/blender"; exit 6 }
$blog = & $blender.FullName -b --factory-startup --python (Join-Path $root "Tools/blender_scripts/vehicle/prep_car.py") -- $src $out
$blog | Select-String "CAR_OK|WHEEL|Error|Traceback"
if (($blog | Select-String "CAR_OK").Count -eq 0) { Write-Error "Blender car prep failed"; exit 6 }
$log = Join-Path $PSScriptRoot "..\Saved\Logs\setup_car.log"
$report = Join-Path $PSScriptRoot "..\Saved\Logs\setup_car.json"
if (Test-Path $report) { Remove-Item $report }
$env:PROJECTA_CAR_SRC = $out
$env:PROJECTA_REPORT = $report
$script = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($PSScriptRoot).ShortPath + "\setup_car.py"
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $proj "-ExecCmds=py $script" -RenderOffscreen -unattended -nosplash -NoSound "-abslog=$log" | Out-Null
Select-String -Path $log -Pattern "\[ProjectACar\]|BuildChassisPhysics|Traceback" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' }
if (-not (Test-Path $report) -or -not (Get-Content $report -Raw | ConvertFrom-Json).ok) { Write-Error "car setup failed; see $log"; exit 7 }
