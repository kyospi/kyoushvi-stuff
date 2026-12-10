# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
# E-08 nightly full run (ENG-04). Spec: docs/kyoushvi/specs/L-tools.md.
#   tools\kyoushvi\nightly.ps1                       # full tier + bench tier, then the morning report
#   tools\kyoushvi\nightly.ps1 -SkipBench -Only "q_1*,p0_12*"   # short manual run (run_all --only globs)
# Runs run_all.py --tier full --jobs 1, then --tier bench --jobs 1, then the hook steps (golden suite, review pack),
# and writes reports\nightly\laporan-<yyyy-MM-dd>.md (Indonesian; reports\ is git-ignored). Raw output per night in
# reports\nightly\<yyyy-MM-dd>\. Exit 0 = all green, 1 = something is red. The agent never registers the scheduled
# task: Kyoushvi creates it himself (command in docs/kyoushvi/specs/L-tools-handoff.md).
param(
    [string]$Root = "",
    [string]$ReportDir = "",
    [string[]]$Only = @(),
    [switch]$SkipBench,
    [switch]$NoLint,
    [string]$Python = "python"
)
$ErrorActionPreference = "Continue"
if (-not $Root) { $Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path }   # $PSScriptRoot is empty in param()
if (-not $ReportDir) { $ReportDir = Join-Path $Root "reports\nightly" }
function Say([string]$Text) { [Console]::Out.WriteLine($Text) }
$Tools = Join-Path $Root "tools\kyoushvi"
$date = Get-Date -Format "yyyy-MM-dd"
$runDir = Join-Path $ReportDir $date
New-Item -ItemType Directory -Path $runDir -Force | Out-Null

function Invoke-Logged([string]$Name, [string[]]$Arguments) {
    # Runs $Python with the arguments, output to <runDir>\<Name>.log; returns the exit code.
    $quoted = $Arguments | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }
    $log = Join-Path $runDir "$Name.log"
    Say ("nightly: {0} started {1} (log {2})" -f $Name, (Get-Date -Format "HH:mm"), $log)
    $process = Start-Process -FilePath $Python -ArgumentList ($quoted -join " ") -WorkingDirectory $Root -NoNewWindow `
        -Wait -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    Say ("nightly: {0} finished {1}, exit {2}" -f $Name, (Get-Date -Format "HH:mm"), $process.ExitCode)
    return $process.ExitCode
}

$runAll = Join-Path $Tools "run_all.py"
$common = @("--jobs", "1")
if ($NoLint) { $common += "--no-lint" }

# 1. Full tier: synthetic + real characters + variants, one Blender at a time (Kyoushvi may be in Blender).
$fullOut = Join-Path $runDir "full"
$fullArgs = @($runAll, "--tier", "full", "--out", $fullOut) + $common
foreach ($glob in ($Only -join ",").Split(",")) {   # -File passes "a,b" as one string: split it here
    if ($glob.Trim()) { $fullArgs += @("--only", $glob.Trim()) }
}
Remove-Item -LiteralPath (Join-Path $fullOut "summary.json") -Force -ErrorAction SilentlyContinue
Invoke-Logged "full" $fullArgs | Out-Null

# 2. Bench tier (P0-08 / X-08 budgets and the > 20 % regression check).
$benchOut = Join-Path $runDir "bench"
Remove-Item -LiteralPath (Join-Path $benchOut "summary.json") -Force -ErrorAction SilentlyContinue
if (-not $SkipBench) {
    Invoke-Logged "bench" (@($runAll, "--tier", "bench", "--out", $benchOut) + $common) | Out-Null
}

# 3. ===== HOOK: golden suite (P0-05) and visual review pack (P0-07) =====
# P0-05 golden suite entry script lives at tools\kyoushvi\golden\run.py; P0-07 review pack plugs into review\pack.py.
# The night run calls each present hook as `python <script> <extra> --out <runDir>\<id>` and reports pass/fail by its
# exit code. When -Only is passed (a targeted manual or test run), a hook runs only if one of the globs matches its id.
# Missing scripts report "belum ada" without turning the night red.
$hooks = @(
    @{ id = "golden"; name = "golden suite (P0-05)"; script = (Join-Path $Tools "golden\run.py"); extra = @() },
    @{ id = "review"; name = "review pack (P0-07)"; script = (Join-Path $Tools "review\pack.py"); extra = @("--change", ("nightly-{0}" -f $date)) }
)
$onlyGlobs = @(($Only -join ",").Split(",") | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$hookResults = @()
foreach ($hook in $hooks) {
    if (-not (Test-Path -LiteralPath $hook.script -PathType Leaf)) {
        $status = "missing"
    } elseif (($onlyGlobs.Count -gt 0) -and -not ($onlyGlobs | Where-Object { $hook.id -like $_ })) {
        $status = "skipped"
    } else {
        $hookArgs = @($hook.script) + $hook.extra + @("--out", (Join-Path $runDir $hook.id))
        $code = Invoke-Logged $hook.id $hookArgs
        $status = if ($code -eq 0) { "pass" } else { "fail" }
    }
    $hookResults += [ordered]@{ name = $hook.name; status = $status }
}
$hooksJson = Join-Path $runDir "hooks.json"
[IO.File]::WriteAllText($hooksJson, (ConvertTo-Json -InputObject @($hookResults)), (New-Object Text.UTF8Encoding $false))
# ===== end HOOK =====

# 4. Morning report.
$report = Join-Path $ReportDir ("laporan-{0}.md" -f $date)
$reportArgs = @((Join-Path $Tools "nightly_report.py"), "--hooks", $hooksJson, "--out", $report, "--date", $date)
$fullSummary = Join-Path $fullOut "summary.json"
$benchSummary = Join-Path $benchOut "summary.json"
if (Test-Path -LiteralPath $fullSummary) { $reportArgs += @("--full", $fullSummary) }
if (Test-Path -LiteralPath $benchSummary) { $reportArgs += @("--bench", $benchSummary) }
if ($SkipBench) { $reportArgs += "--bench-skipped" }
$code = Invoke-Logged "report" $reportArgs
Say ("nightly: report {0}" -f $report)
exit $code
