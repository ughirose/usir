<#
.SYNOPSIS
  Read-only verification of Windows PC rebuild readiness for USIR (DEV-97).
.DESCRIPTION
  Checks installed tool versions against scripts/pc_rebuild/manifest.json,
  verifies Git global configuration, GitHub CLI authentication, repository
  lockfiles, and optionally runs fast smoke tests. Compatible with Windows
  PowerShell 5.1+.
#>
[CmdletBinding()]
param(
    [string]$ManifestPath = "",
    [string]$RepoPath = "",
    [switch]$SkipAuthCheck,
    [switch]$RunSmokeTests,
    [string]$JsonOut = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
if ([string]::IsNullOrWhiteSpace($ManifestPath)) {
    $ManifestPath = Join-Path $ScriptDir "manifest.json"
}

function Parse-SemVer {
    param([string]$Text)
    if ([string]::IsNullOrWhiteSpace($Text)) { return $null }
    $m = [regex]::Match($Text, '(\d+)\.(\d+)(?:\.(\d+))?')
    if (-not $m.Success) { return $null }
    $major = [int]$m.Groups[1].Value
    $minor = [int]$m.Groups[2].Value
    $patch = if ($m.Groups[3].Success -and $m.Groups[3].Value -ne "") { [int]$m.Groups[3].Value } else { 0 }
    return [System.Version]::new($major, $minor, $patch)
}

function Test-VersionBounds {
    param(
        [System.Version]$Actual,
        [string]$MinVersion,
        [string]$MaxVersionExclusive
    )
    if ($null -eq $Actual) { return $false }
    if (-not [string]::IsNullOrWhiteSpace($MinVersion)) {
        $minV = Parse-SemVer $MinVersion
        if ($Actual -lt $minV) { return $false }
    }
    if (-not [string]::IsNullOrWhiteSpace($MaxVersionExclusive)) {
        $maxV = Parse-SemVer $MaxVersionExclusive
        if ($Actual -ge $maxV) { return $false }
    }
    return $true
}

function Get-ToolVersionLine {
    param([string]$CommandName)
    $cmd = Get-Command $CommandName -ErrorAction SilentlyContinue
    if ($null -eq $cmd) { return $null }
    try {
        $out = & $CommandName --version 2>&1 | Select-Object -First 1
        return [string]$out
    } catch {
        return $null
    }
}

$sw = [System.Diagnostics.Stopwatch]::StartNew()

if (-not (Test-Path $ManifestPath)) {
    Write-Error "Manifest not found: $ManifestPath"
    exit 2
}

$manifest = Get-Content -Path $ManifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$checks = New-Object System.Collections.Generic.List[object]

function Add-Check {
    param(
        [string]$Name,
        [bool]$Required,
        [bool]$Passed,
        [string]$Detail
    )
    $checks.Add([pscustomobject]@{
        name     = $Name
        required = $Required
        passed   = $Passed
        detail   = $Detail
    })
}

# 1. Winget availability
$wingetLine = Get-ToolVersionLine "winget"
Add-Check -Name "tool:winget" -Required $true -Passed ($null -ne $wingetLine) -Detail ($(if ($wingetLine) { $wingetLine.Trim() } else { "NOT_FOUND" }))

# 2. Core & optional packages from manifest
foreach ($pkg in $manifest.winget_packages) {
    $line = Get-ToolVersionLine $pkg.command
    $ver = Parse-SemVer $line
    $ok = ($null -ne $ver) -and (Test-VersionBounds -Actual $ver -MinVersion $pkg.min_version -MaxVersionExclusive $pkg.max_version_exclusive)
    $detail = if ($null -eq $line) {
        "NOT_FOUND (winget id: $($pkg.id))"
    } else {
        "$($ver.ToString()) [req >=$($pkg.min_version)$(if ($pkg.max_version_exclusive) { ", <$($pkg.max_version_exclusive)" })]"
    }
    Add-Check -Name "tool:$($pkg.command)" -Required ([bool]$pkg.required) -Passed $ok -Detail $detail
}

# 3. pnpm check
$pnpmLine = Get-ToolVersionLine "pnpm"
$pnpmVer = Parse-SemVer $pnpmLine
$pnpmOk = ($null -ne $pnpmVer) -and (Test-VersionBounds -Actual $pnpmVer -MinVersion $manifest.pnpm.min_version -MaxVersionExclusive $manifest.pnpm.max_version_exclusive)
$pnpmDetail = if ($null -eq $pnpmLine) {
    "NOT_FOUND (target: pnpm@$($manifest.pnpm.exact_version))"
} else {
    "$($pnpmVer.ToString()) [req >=$($manifest.pnpm.min_version), <$($manifest.pnpm.max_version_exclusive)]"
}
Add-Check -Name "tool:pnpm" -Required $true -Passed $pnpmOk -Detail $pnpmDetail

# 4. Git global config
foreach ($prop in $manifest.git_global_config.PSObject.Properties) {
    $actualVal = ""
    try {
        $actualVal = (& git config --global --get $prop.Name 2>$null | Select-Object -First 1)
    } catch {
        $actualVal = ""
    }
    $ok = ($actualVal -eq $prop.Value)
    Add-Check -Name "git:$($prop.Name)" -Required $true -Passed $ok -Detail ("actual='{0}' expected='{1}'" -f $actualVal, $prop.Value)
}

# 5. GitHub CLI auth
if (-not $SkipAuthCheck) {
    $authOk = $false
    $authDetail = "gh not installed"
    if (Get-Command gh -ErrorAction SilentlyContinue) {
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $authOut = @(& gh auth status 2>&1)
        $authExit = $LASTEXITCODE
        $ErrorActionPreference = $prevEap
        $authOk = ($authExit -eq 0)
        $authDetail = (($authOut | Select-Object -First 3) -join " | ").Trim()
    }
    Add-Check -Name "auth:gh" -Required $true -Passed $authOk -Detail $authDetail
}

# 6. Repository structure & optional smoke tests
if (-not [string]::IsNullOrWhiteSpace($RepoPath)) {
    $hasPkg = Test-Path (Join-Path $RepoPath "package.json")
    $hasPnpmLock = Test-Path (Join-Path $RepoPath "pnpm-lock.yaml")
    $hasUvLock = Test-Path (Join-Path $RepoPath "python\uv.lock")
    Add-Check -Name "repo:lockfiles" -Required $true -Passed ($hasPkg -and $hasPnpmLock -and $hasUvLock) -Detail ("package.json={0} pnpm-lock={1} uv.lock={2}" -f $hasPkg, $hasPnpmLock, $hasUvLock)

    if ($RunSmokeTests -and $hasPkg -and $hasPnpmLock -and $hasUvLock) {
        $hasTsDist = Test-Path (Join-Path $RepoPath "packages\usir-core\dist\index.js")
        Add-Check -Name "repo:ts_dist" -Required $true -Passed $hasTsDist -Detail ("packages/usir-core/dist/index.js={0}" -f $hasTsDist)

        if (-not $hasTsDist) {
            Add-Check -Name "smoke:ts_py_interop" -Required $true -Passed $false -Detail "SKIPPED (missing packages/usir-core/dist/index.js; run pnpm run build)"
            Add-Check -Name "smoke:py_rebuild" -Required $true -Passed $false -Detail "SKIPPED (missing packages/usir-core/dist/index.js; run pnpm run build)"
        } else {
            Push-Location $RepoPath
            try {
                $prevEap = $ErrorActionPreference
                $ErrorActionPreference = "Continue"

                $tsSw = [System.Diagnostics.Stopwatch]::StartNew()
                $tsOut = @(& pnpm exec vitest run packages/usir-core/tests/usir-forge.test.ts 2>&1)
                $tsExit = $LASTEXITCODE
                $tsSw.Stop()
                $tsDetail = ("exit={0} elapsed={1:N2}s" -f $tsExit, $tsSw.Elapsed.TotalSeconds)
                if ($tsExit -ne 0) {
                    $tsTail = (($tsOut | Select-Object -Last 3) -join " | ").Trim()
                    if (-not [string]::IsNullOrWhiteSpace($tsTail)) { $tsDetail += " err=" + $tsTail }
                }
                Add-Check -Name "smoke:ts_py_interop" -Required $true -Passed ($tsExit -eq 0) -Detail $tsDetail

                $pySw = [System.Diagnostics.Stopwatch]::StartNew()
                Push-Location (Join-Path $RepoPath "python")
                try {
                    $pyOut = @(& uv run --locked pytest -q tests/test_pc_rebuild.py 2>&1)
                    $pyExit = $LASTEXITCODE
                } finally {
                    Pop-Location
                }
                $pySw.Stop()
                $pyDetail = ("exit={0} elapsed={1:N2}s" -f $pyExit, $pySw.Elapsed.TotalSeconds)
                if ($pyExit -ne 0) {
                    $pyTail = (($pyOut | Select-Object -Last 3) -join " | ").Trim()
                    if (-not [string]::IsNullOrWhiteSpace($pyTail)) { $pyDetail += " err=" + $pyTail }
                }
                Add-Check -Name "smoke:py_rebuild" -Required $true -Passed ($pyExit -eq 0) -Detail $pyDetail

                $ErrorActionPreference = $prevEap
            } finally {
                Pop-Location
            }
        }
    }
}

$sw.Stop()

$requiredFailed = @($checks | Where-Object { $_.required -and -not $_.passed })
$optionalFailed = @($checks | Where-Object { -not $_.required -and -not $_.passed })
$overallOk = ($requiredFailed.Count -eq 0)

$report = [pscustomobject]@{
    schema          = "usir.pc_rebuild_verify/1"
    timestamp_utc   = (Get-Date).ToUniversalTime().ToString("o")
    ok              = $overallOk
    elapsed_seconds = [math]::Round($sw.Elapsed.TotalSeconds, 3)
    required_passed = @($checks | Where-Object { $_.required -and $_.passed }).Count
    required_total  = @($checks | Where-Object { $_.required }).Count
    optional_failed = $optionalFailed.Count
    checks          = $checks
}

if (-not [string]::IsNullOrWhiteSpace($JsonOut)) {
    $parentDir = Split-Path -Parent $JsonOut
    if (-not [string]::IsNullOrWhiteSpace($parentDir) -and -not (Test-Path $parentDir)) {
        New-Item -ItemType Directory -Force -Path $parentDir | Out-Null
    }
    $jsonText = $report | ConvertTo-Json -Depth 6
    [System.IO.File]::WriteAllText($JsonOut, $jsonText, [System.Text.UTF8Encoding]::new($false))
}

Write-Output ("PC Rebuild Verify: ok={0} required={1}/{2} optional_missing={3} elapsed={4:N2}s" -f $overallOk, $report.required_passed, $report.required_total, $report.optional_failed, $report.elapsed_seconds)
foreach ($c in $checks) {
    $tag = if ($c.passed) { "PASS" } elseif ($c.required) { "FAIL" } else { "WARN" }
    Write-Output ("  [{0}] {1}: {2}" -f $tag, $c.name, $c.detail)
}

if ($overallOk) { exit 0 } else { exit 1 }
