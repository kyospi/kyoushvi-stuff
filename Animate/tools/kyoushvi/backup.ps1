# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
# P0-02 off-disk backup (ENG-06, decision D-10). Spec: docs/kyoushvi/specs/L-tools.md.
#   tools\kyoushvi\backup.ps1 -Dest D:\AnimateBackup           # bundle + script copy + prune, prints the age
#   tools\kyoushvi\backup.ps1 -Dest D:\AnimateBackup -Check    # only report the newest bundle's age (red > 24 h)
# Writes <Dest>\animate-<yyyy-MM-dd>.bundle (git bundle --all of -Repo, default: the checkout this script is in),
# mirrors tools\kyoushvi and tests\kyoushvi to <Dest>\scripts and the harness's top-level *.py/*.md to
# <Dest>\scripts\harness. Never copies game assets, .blend or motion files. Keeps the newest -Keep bundles.
# Exit 0 = ok, 1 = failed or the newest bundle is older than -MaxAgeHours. The agent never registers a scheduled
# task: Kyoushvi creates it himself (command in docs/kyoushvi/specs/L-tools-handoff.md).
param(
    [Parameter(Mandatory = $true)][string]$Dest,
    [string]$Repo = "",
    [string]$HarnessDir = "E:\Keshii\Dev\test-runs",
    [int]$Keep = 14,
    [double]$MaxAgeHours = 24,
    [switch]$Check
)
$ErrorActionPreference = "Continue"
if (-not $Repo) { $Repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path }   # $PSScriptRoot is empty in param()
function Say([string]$Text) { [Console]::Out.WriteLine($Text) }   # never mixes into a function's return value
# Asset and generated files that never go into the plain-file copy (the bundle holds only tracked files anyway).
$NeverCopy = @("*.blend", "*.blend1", "*.blend2", "*.vmd", "*.vpd", "*.pmx", "*.pmd", "*.fbx", "*.glb", "*.gltf",
    "*.vrm", "*.obj", "*.png", "*.jpg", "*.jpeg", "*.dds", "*.tga", "*.exr", "*.hdr", "*.webp", "*.mp4", "*.mov",
    "*.avi", "*.wav", "*.ttf", "*.otf", "*.zip", "*.bundle")
$NeverCopyDirs = @("out", "__pycache__", ".runtime", ".ruff_cache", "renders", "reports")

function Write-Age {
    # Prints the newest bundle's age; returns $true when it is within the limit.
    $newest = Get-ChildItem -Path $Dest -Filter "animate-*.bundle" -File -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $newest) {
        Say ("backup: no animate-*.bundle in {0} (RED, limit {1} h)" -f $Dest, $MaxAgeHours)
        return $false
    }
    $age = ((Get-Date) - $newest.LastWriteTime).TotalHours
    $ok = $age -le $MaxAgeHours
    $verdict = if ($ok) { "GREEN" } else { "RED" }
    Say ("backup: newest bundle {0}, age {1} h ({2}, limit {3} h)" -f $newest.Name,
        [math]::Round($age, 1).ToString([Globalization.CultureInfo]::InvariantCulture), $verdict, $MaxAgeHours)
    return $ok
}

function Copy-Tree([string]$Source, [string]$Target, [string[]]$Files, [switch]$TopOnly) {
    # robocopy: exit codes below 8 mean success.
    if (-not (Test-Path -LiteralPath $Source -PathType Container)) {
        Say ("backup: skip copy, {0} not found" -f $Source)
        return $true
    }
    $arguments = @($Source, $Target) + $Files + @("/XF") + $NeverCopy + @("/XD") + $NeverCopyDirs +
        @("/R:1", "/W:1", "/NFL", "/NDL", "/NJH", "/NJS", "/NP")
    $arguments += if ($TopOnly) { @("/LEV:1") } else { @("/MIR") }
    & robocopy @arguments | Out-Null
    if ($LASTEXITCODE -ge 8) {
        Say ("backup: FAILED copying {0} (robocopy exit {1})" -f $Source, $LASTEXITCODE)
        return $false
    }
    return $true
}

if (-not (Test-Path -LiteralPath $Dest -PathType Container)) {
    if ($Check) {
        Say ("backup: folder {0} does not exist (RED)" -f $Dest)
        exit 1
    }
    New-Item -ItemType Directory -Path $Dest -Force | Out-Null
}
$Dest = (Resolve-Path -LiteralPath $Dest).Path
if ($Check) {
    if (Write-Age) { exit 0 } else { exit 1 }
}

$failed = $false
$started = Get-Date
$name = "animate-{0}.bundle" -f (Get-Date -Format "yyyy-MM-dd")
$final = Join-Path $Dest $name
$temp = "$final.tmp"
Remove-Item -LiteralPath $temp -Force -ErrorAction SilentlyContinue
# A temp name first: a failed run never leaves a broken bundle under the real name.
& git -C $Repo bundle create -q $temp --all
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $temp)) {
    Say ("backup: FAILED git bundle create from {0} (exit {1})" -f $Repo, $LASTEXITCODE)
    $failed = $true
} else {
    & git -C $Repo bundle verify -q $temp 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Say ("backup: FAILED git bundle verify {0}" -f $temp)
        Remove-Item -LiteralPath $temp -Force -ErrorAction SilentlyContinue
        $failed = $true
    } else {
        Move-Item -LiteralPath $temp -Destination $final -Force
        $mb = (Get-Item -LiteralPath $final).Length / 1MB
        Say ("backup: wrote {0} ({1} MB) from {2}" -f $final,
            [math]::Round($mb, 1).ToString([Globalization.CultureInfo]::InvariantCulture), $Repo)
    }
}

$scripts = Join-Path $Dest "scripts"
foreach ($part in @("tools\kyoushvi", "tests\kyoushvi")) {
    if (-not (Copy-Tree (Join-Path $Repo $part) (Join-Path $scripts $part) @())) { $failed = $true }
}
if (-not (Copy-Tree $HarnessDir (Join-Path $scripts "harness") @("*.py", "*.md") -TopOnly)) { $failed = $true }

# Keep the newest $Keep bundles (the date in the name sorts in time order).
$old = Get-ChildItem -Path $Dest -Filter "animate-*.bundle" -File | Sort-Object Name -Descending |
    Select-Object -Skip $Keep
foreach ($file in $old) {
    Remove-Item -LiteralPath $file.FullName -Force
    Say ("backup: removed old {0}" -f $file.Name)
}
Say ("backup: done in {0} s" -f [math]::Round(((Get-Date) - $started).TotalSeconds))
$fresh = Write-Age
if ($failed -or -not $fresh) { exit 1 }
exit 0
