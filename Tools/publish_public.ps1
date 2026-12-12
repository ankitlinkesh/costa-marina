# Copy the publishable files of the last commit to the public repo (github.com/ankitlinkesh/costa-marina), commit and push.
# Usage: .\Tools\publish_public.ps1 "commit message" [-DryRun]
# Left out: Git LFS files (Unreal assets, .blend, images), BeamNG.Earth / Google-derived files, backups, third-party tools, files over 25 MB.
# README.md and docs/media are kept by hand in the public repo.
param([Parameter(Mandatory)][string]$Message, [string]$Public = "$PSScriptRoot\..\..\costa-marina", [switch]$DryRun)
$src = (Resolve-Path "$PSScriptRoot\..").Path
$Public = (Resolve-Path $Public).Path
if ((git -C $Public remote get-url origin) -notmatch 'ankitlinkesh/costa-marina') { throw "$Public is not the public repo" }
if (git -C $Public status --porcelain) { throw "$Public has uncommitted changes" }
$lfs = @{}; git -C $src -c core.quotepath=off lfs ls-files -n | ForEach-Object { $lfs[$_] = 1 }
$keep = git -C $src -c core.quotepath=off ls-tree -r -l HEAD | ForEach-Object {
    $meta, $path = $_ -split "`t", 2
    if (-not $lfs.ContainsKey($path) -and [long]($meta -split '\s+')[3] -le 25MB -and $path -ne 'README.md' -and
        $path -notmatch '(?i)google|3dtiles|photoreal|beamng|bne|^Data/Backup/|/blendkit/|^Tools/blender-mcp/|render_log\.txt$|\.(exe|dll|blend1?|lnk)$') { $path }
}
if ($keep.Count -lt 100) { throw "only $($keep.Count) files selected" }
$dirty = git -C $src diff --name-only HEAD
if ($keep | Where-Object { $dirty -contains $_ }) { throw "commit the changed files first" }
# SOURCES.md files quote the photographers' own public contact lines
$bad = $keep | Where-Object { Select-String -LiteralPath "$src\$_" -Quiet -Pattern $(if ($_ -like '*/SOURCES.md') { 'ghp_[A-Za-z0-9]{20}' } else { '[\w.]+@gmail\.com' }), 'ghp_[A-Za-z0-9]{20}|sk-[A-Za-z0-9]{20}|AIza[0-9A-Za-z_-]{30}' }
if ($bad) { throw "possible secret or e-mail address in: $($bad -join ', ')" }
$set = @{}; $keep | ForEach-Object { $set[$_] = 1 }
$gone = git -C $Public -c core.quotepath=off ls-files | Where-Object { -not $set.ContainsKey($_) -and $_ -ne 'README.md' -and $_ -notlike 'docs/media/*' }
"$($keep.Count) files selected, $(@($gone).Count) to remove: $(@($gone | Select-Object -First 10) -join ', ')"
if ($DryRun) { return }
foreach ($f in $keep) {
    $to = Join-Path $Public $f
    New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
    Copy-Item -LiteralPath "$src\$f" $to -Force
}
foreach ($f in $gone) { git -C $Public rm -q -- $f }
git -C $Public add -A
git -C $Public diff --cached --stat | Select-Object -Last 15
git -C $Public commit -q -m $Message
git -C $Public push -q
git -C $Public fetch -q
if ((git -C $Public rev-parse HEAD) -ne (git -C $Public rev-parse origin/main)) { throw "push did not reach GitHub" }
"pushed $(git -C $Public log --oneline -1)"
