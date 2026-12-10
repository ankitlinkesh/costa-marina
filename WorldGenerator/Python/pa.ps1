# Runs the Project A geo pipeline inside the projecta-geo conda environment.
#   .\pa.ps1 all --world chn_mah_proto
#   .\pa.ps1 test            (runs the pytest suite)
# Set PROJECTA_MAMBA if mamba.exe is somewhere else.
$ErrorActionPreference = "Stop"
$mamba = if ($env:PROJECTA_MAMBA) { $env:PROJECTA_MAMBA } else { "C:\AI\Miniforge3\Library\bin\mamba.exe" }
if (-not $env:MAMBA_ROOT_PREFIX) { $env:MAMBA_ROOT_PREFIX = Split-Path (Split-Path (Split-Path $mamba)) }
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent (Split-Path -Parent $here)
Push-Location $here
try {
    if ($args.Count -ge 1 -and $args[0] -eq "test") {
        & $mamba run -n projecta-geo python -m pytest (Join-Path $root "Tests\python") -q @($args | Select-Object -Skip 1)
    } else {
        & $mamba run -n projecta-geo python -m projecta_geo @args
    }
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
