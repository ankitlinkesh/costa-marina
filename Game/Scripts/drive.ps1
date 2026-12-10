# Play the game (the car at the map's PlayerStart). With -Auto <seconds> the car follows the road on full throttle (steering at the middle of the road ahead), logs speed,
# distance and wheel contact once a second, takes four screenshots (Saved/Screenshots/WindowsEditor/drive_*.png) and quits.
# Usage: .\Game\Scripts\drive.ps1            (play; close the window to stop)
#        .\Game\Scripts\drive.ps1 -Auto 25   (automatic test)
#        -Map /Game/BNE/L_bne_mylapore      (another level than the default map)
param([int]$Auto = 0, [string]$Map = "", [double]$Time = -1, [double]$DayMinutes = -1, [string]$Spawn = "", [string]$Exec = "")
$UE = if ($env:PROJECTA_UE_ROOT) { $env:PROJECTA_UE_ROOT } else { "C:\Program Files\UE_5.8" }
$proj = (Resolve-Path (Join-Path $PSScriptRoot "..\ProjectA.uproject")).Path
$log = Join-Path $PSScriptRoot "..\Saved\Logs\drive.log"
$ueArgs = @($proj) + $(if ($Map) { @($Map) } else { @() }) + @("-game", "-windowed", "-ResX=1600", "-ResY=900", "-nosplash", "-abslog=$log")
if ($Auto -gt 0) { $ueArgs += @("-PAAutoDrive=$Auto", "-unattended", "-NoSound") }
# -Time <hours>: start the day-night cycle at that local solar time; -DayMinutes <m>: real minutes per game day (0 = still)
if ($Time -ge 0) { $ueArgs += "-PATime=$Time" }
if ($DayMinutes -ge 0) { $ueArgs += "-PADayMinutes=$DayMinutes" }
# -Exec "stat gpu,stat unit": console commands at start (shown on the screenshots)
if ($Exec) { $ueArgs += "-ExecCmds=$Exec" }
# -Spawn <place>: start at a named place (default map) or at "X,Y,Z,Yaw" in Unreal cm / degrees
$places = @{ "napier" = "1081568,-2662821,130,103.3"; "napier_south" = "1076554,-2648148,376,-76.6" }
if ($Spawn) { $s = if ($places.ContainsKey($Spawn.ToLower())) { $places[$Spawn.ToLower()] } else { $Spawn }; $ueArgs += "-PASpawn=$s" }
& "$UE\Engine\Binaries\Win64\UnrealEditor.exe" @ueArgs | Out-Null
if ($Auto -gt 0) {
    Select-String -Path $log -Pattern "\[ProjectACar\]|car ready|LogProjectACar: Error|Fatal" | ForEach-Object { $_.Line -replace '^\[[^\]]*\]\[[^\]]*\]', '' }
}
