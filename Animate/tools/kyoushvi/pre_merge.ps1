# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
# Merge gate (P0-03): runs run_all in the branch's worktree and fast-forwards only when it is green.
#   tools\kyoushvi\pre_merge.ps1 lane/g-spring            # check only
#   tools\kyoushvi\pre_merge.ps1 lane/g-spring -Merge     # check, then git merge --ff-only
# Other options go to pre_merge.py as they are, e.g. -- --skip-harness --jobs 1
param(
    [Parameter(Mandatory = $true, Position = 0)][string]$Branch,
    [switch]$Merge,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest
)
$script = Join-Path $PSScriptRoot "pre_merge.py"
$arguments = @($script, $Branch)
if ($Merge) { $arguments += "--merge" }
if ($Rest) { $arguments += $Rest }
& python @arguments
exit $LASTEXITCODE
