# Render the redesigned street in the dressed scene. Usage: .\06_buildings_preview.ps1 <tag> <camera,...> [-Res 1280x720] [-Samples 48]
# [-Buildings 06_buildings_modern.blend]  (made by 06_buildings_build.py --modern WALL --out 06_buildings_modern.blend)
param([Parameter(Mandatory)][string]$Tag, [string[]]$Cams, [string]$Res = "1280x720", [int]$Samples = 48, [string]$Buildings = "06_buildings_modern.blend")
$art = Split-Path $PSScriptRoot
$dir = Join-Path $art "blend_preview"
if (Test-Path $dir) { Remove-Item "$dir\*.blend" }    # hard links: the files in blend/ stay
New-Item -ItemType Directory -Force $dir | Out-Null
foreach ($n in "01_ground", "02_napier_bridge", "03_roads", "04_beach_sea", "07_dressing") { New-Item -ItemType HardLink "$dir\$n.blend" -Target "$art\blend\$n.blend" | Out-Null }
New-Item -ItemType HardLink "$dir\06_buildings.blend" -Target "$art\blend\$Buildings" | Out-Null
$blender = Join-Path $art "..\..\..\Tools\blender\blender-5.3.0-windows-x64\blender.exe"
& $blender -b "$dir\07_dressing.blend" --python-exit-code 3 --python "$PSScriptRoot\06_buildings_preview.py" -- $Tag @Cams --res $Res --samples $Samples 2>&1 |
    Select-String 'CYCLES|samples=|Error|Warning: .*(lib|find)|Traceback|line \d+' | Select-Object -First 30 | ForEach-Object Line