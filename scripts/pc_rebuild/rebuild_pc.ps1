<#
.SYNOPSIS
  Idempotent 30-minute Windows PC rebuild orchestrator for USIR (DEV-97).
.DESCRIPTION
  Executes the 6-phase rebuild pipeline defined in manifest.json:
    Phase 0: Preflight & network check
    Phase 1: Core toolchain install (winget + pnpm + git global config)
    Phase 2: Interactive authentication check/login (gh)
    Phase 3: Repository clone / sync
    Phase 4: Locked dependency hydration (pnpm + uv)
    Phase 5: Environment & smoke verification
  Supports -DryRun for zero-mutation rehearsal and JSON timing output.
  Compatible with Windows PowerShell 5.1+.
#>
[CmdletBinding()]
param(
    [string]$ManifestPath = "",
    [string]$TargetDir = "",
    [switch]$DryRun,
    [switch]$SkipWinget,
    [switch]$SkipOptional,
    [switch]$SkipAuth,
    [switch]$SkipClone,
    [switch]$SkipDeps,
    [switch]$SkipVerify,
    [switch]$SkipNetworkCheck,
    [switch]$RunSmokeTests,
    [string]$JsonReportPath = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
if ([string]::IsNullOrWhiteSpace($ManifestPath)) {
    $ManifestPath = Join-Path $ScriptDir "manifest.json"
}

if (-not (Test-Path $ManifestPath)) {
    Write-Error "Manifest not found: $ManifestPath"
    exit 2
}

$manifest = Get-Content -Path $ManifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
if ([string]::IsNullOrWhiteSpace($TargetDir)) {
    $TargetDir = $manifest.repo.default_dir
}

$totalSw = [System.Diagnostics.Stopwatch]::StartNew()
$phaseResults = New-Object System.Collections.Generic.List[object]

function Test-TcpEndpoint {
    param(
        [string]$HostName,
        [int]$Port = 443,
        [int]$TimeoutMs = 5000
    )
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($HostName, $Port, $null, $null)
        if (-not $iar.AsyncWaitHandle.WaitOne($TimeoutMs, $false)) {
            return $false
        }
        $client.EndConnect($iar)
        return $true
    } catch {
        return $false
    } finally {
        $client.Dispose()
    }
}

function Test-HttpsEndpoint {
    param(
        [string]$Url,
        [int]$TimeoutMs = 5000
    )
    try {
        [System.Net.ServicePointManager]::SecurityProtocol = [System.Net.ServicePointManager]::SecurityProtocol -bor [System.Net.SecurityProtocolType]::Tls12
        $req = [System.Net.HttpWebRequest]::Create($Url)
        $req.Method = "HEAD"
        $req.Timeout = $TimeoutMs
        $req.ReadWriteTimeout = $TimeoutMs
        $req.AllowAutoRedirect = $true
        $resp = $req.GetResponse()
        try {
            $code = [int]$resp.StatusCode
            return ($code -ge 200 -and $code -lt 500 -and $code -ne 407)
        } finally {
            $resp.Close()
        }
    } catch [System.Net.WebException] {
        if ($null -ne $_.Exception.Response) {
            $code = [int]$_.Exception.Response.StatusCode
            $_.Exception.Response.Close()
            return ($code -ge 200 -and $code -lt 500 -and $code -ne 407)
        }
        return $false
    } catch {
        return $false
    }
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
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            $out = & $CommandName --version 2>&1 | Select-Object -First 1
            return [string]$out
        } finally {
            $ErrorActionPreference = $prevEap
        }
    } catch {
        return $null
    }
}

function Invoke-StepCommand {
    param(
        [string]$Label,
        [string]$DisplayCmd,
        [scriptblock]$Action
    )
    if ($DryRun) {
        Write-Output ("  [DRY-RUN] {0}: {1}" -f $Label, $DisplayCmd)
        return
    }
    Write-Output ("  [RUN] {0}: {1}" -f $Label, $DisplayCmd)
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $Action
    } finally {
        $ErrorActionPreference = $prevEap
    }
}

function Run-Phase {
    param(
        [string]$PhaseId,
        [string]$PhaseName,
        [int]$BudgetSec,
        [scriptblock]$Body
    )
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $status = "ok"
    $note = ""
    Write-Output ("=== {0}: {1} (budget {2}s) ===" -f $PhaseId, $PhaseName, $BudgetSec)
    try {
        & $Body
    } catch {
        $status = "failed"
        $note = $_.Exception.Message
        $sw.Stop()
        $phaseResults.Add([pscustomobject]@{
            id              = $PhaseId
            name            = $PhaseName
            status          = $status
            elapsed_seconds = [math]::Round($sw.Elapsed.TotalSeconds, 3)
            budget_seconds  = $BudgetSec
            note            = $note
        })
        throw
    }
    $sw.Stop()
    $phaseResults.Add([pscustomobject]@{
        id              = $PhaseId
        name            = $PhaseName
        status          = $status
        elapsed_seconds = [math]::Round($sw.Elapsed.TotalSeconds, 3)
        budget_seconds  = $BudgetSec
        note            = $note
    })
}

# Phase 0: Preflight
Run-Phase -PhaseId "phase0_preflight" -PhaseName "Preflight & Network Check" -BudgetSec 120 -Body {
    $psVer = $PSVersionTable.PSVersion.ToString()
    Write-Output ("  PowerShell: {0} | TargetDir: {1} | DryRun: {2}" -f $psVer, $TargetDir, [bool]$DryRun)
    if (-not $DryRun) {
        if (-not (Get-Command winget -ErrorAction SilentlyContinue) -and -not $SkipWinget) {
            throw "winget is not available. Install App Installer from Microsoft Store first."
        }
        if (-not $SkipNetworkCheck) {
            $netSw = [System.Diagnostics.Stopwatch]::StartNew()
            $reachable = Test-TcpEndpoint -HostName "github.com" -Port 443 -TimeoutMs 5000
            if ($reachable) {
                $netSw.Stop()
                Write-Output ("  [OK] HTTPS tcp://github.com:443 reachable ({0:N2}s)" -f $netSw.Elapsed.TotalSeconds)
            } else {
                $httpsOk = Test-HttpsEndpoint -Url "https://github.com" -TimeoutMs 5000
                $netSw.Stop()
                if (-not $httpsOk) {
                    throw "HTTPS connectivity check failed for github.com:443 and https://github.com (timeout 5000ms)."
                }
                Write-Output ("  [OK] HTTPS https://github.com reachable via HTTP/proxy fallback ({0:N2}s)" -f $netSw.Elapsed.TotalSeconds)
            }
        } else {
            Write-Output "  [SKIP] network check skipped (-SkipNetworkCheck)"
        }
    } else {
        Write-Output "  [DRY-RUN] check: winget --version; tcp://github.com:443 (fallback https://github.com)"
    }
}

# Phase 1: Core Toolchain
Run-Phase -PhaseId "phase1_toolchain" -PhaseName "Core Toolchain Installation" -BudgetSec 480 -Body {
    if (-not $SkipWinget) {
        foreach ($pkg in $manifest.winget_packages) {
            if (-not $pkg.required -and $SkipOptional) {
                Write-Output ("  [SKIP] optional package {0}" -f $pkg.id)
                continue
            }
            $existing = Get-Command $pkg.command -ErrorAction SilentlyContinue
            if ($null -ne $existing) {
                $verLine = Get-ToolVersionLine $pkg.command
                $ver = Parse-SemVer $verLine
                $verOk = ($null -ne $ver) -and (Test-VersionBounds -Actual $ver -MinVersion $pkg.min_version -MaxVersionExclusive $pkg.max_version_exclusive)
                if ($verOk) {
                    Write-Output ("  [OK] {0} {1} satisfies ({2})" -f $pkg.command, $ver.ToString(), $pkg.id)
                    continue
                }
                $verText = if ($null -ne $ver) { $ver.ToString() } else { "unknown" }
                Write-Output ("  [WARN] {0} {1} out of bounds for {2} (req >={3}) -> installing" -f $pkg.command, $verText, $pkg.id, $pkg.min_version)
            }
            $cmdText = "winget install --id $($pkg.id) --exact --source winget --accept-package-agreements --accept-source-agreements --silent"
            Invoke-StepCommand -Label "winget:$($pkg.id)" -DisplayCmd $cmdText -Action {
                & winget install --id $pkg.id --exact --source winget --accept-package-agreements --accept-source-agreements --silent
                if ($LASTEXITCODE -ne 0) { throw "winget install failed for $($pkg.id) (exit $LASTEXITCODE)" }
            }
        }
    } else {
        Write-Output "  [SKIP] winget phase skipped (-SkipWinget)"
    }

    # pnpm exact version
    $pnpmCmd = Get-Command pnpm -ErrorAction SilentlyContinue
    $pnpmSatisfied = $false
    if ($null -ne $pnpmCmd) {
        $pnpmVer = Parse-SemVer (Get-ToolVersionLine "pnpm")
        if (($null -ne $pnpmVer) -and (Test-VersionBounds -Actual $pnpmVer -MinVersion $manifest.pnpm.min_version -MaxVersionExclusive $manifest.pnpm.max_version_exclusive)) {
            $pnpmSatisfied = $true
            Write-Output ("  [OK] pnpm {0} satisfies ({1})" -f $pnpmVer.ToString(), $pnpmCmd.Source)
        } else {
            $pText = if ($null -ne $pnpmVer) { $pnpmVer.ToString() } else { "unknown" }
            Write-Output ("  [WARN] pnpm {0} out of bounds (req >={1}, <{2}) -> installing pnpm@{3}" -f $pText, $manifest.pnpm.min_version, $manifest.pnpm.max_version_exclusive, $manifest.pnpm.exact_version)
        }
    }
    if (-not $pnpmSatisfied) {
        $pnpmInstall = "npm install -g pnpm@$($manifest.pnpm.exact_version)"
        Invoke-StepCommand -Label "pnpm" -DisplayCmd $pnpmInstall -Action {
            & npm install -g ("pnpm@" + $manifest.pnpm.exact_version)
            if ($LASTEXITCODE -ne 0) { throw "npm install pnpm failed (exit $LASTEXITCODE)" }
        }
    }

    # git global config
    foreach ($prop in $manifest.git_global_config.PSObject.Properties) {
        $cur = ""
        if (Get-Command git -ErrorAction SilentlyContinue) {
            $cur = (& git config --global --get $prop.Name 2>$null | Select-Object -First 1)
        }
        if ($cur -eq $prop.Value) {
            Write-Output ("  [OK] git config {0}={1}" -f $prop.Name, $prop.Value)
        } else {
            $cfgCmd = "git config --global $($prop.Name) $($prop.Value)"
            Invoke-StepCommand -Label "git-config" -DisplayCmd $cfgCmd -Action {
                & git config --global $prop.Name $prop.Value
                if ($LASTEXITCODE -ne 0) { throw "git config failed for $($prop.Name)" }
            }
        }
    }
}

# Phase 2: Interactive Auth
Run-Phase -PhaseId "phase2_auth" -PhaseName "Interactive Auth Recovery" -BudgetSec 240 -Body {
    if ($SkipAuth) {
        Write-Output "  [SKIP] auth phase skipped (-SkipAuth)"
        return
    }
    $authed = $false
    if (Get-Command gh -ErrorAction SilentlyContinue) {
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $null = & gh auth status 2>&1
        $authed = ($LASTEXITCODE -eq 0)
        $ErrorActionPreference = $prevEap
    }
    if ($authed) {
        Write-Output "  [OK] gh already authenticated"
        return
    }
    Invoke-StepCommand -Label "gh-auth" -DisplayCmd "gh auth login -p https -w && gh auth setup-git" -Action {
        & gh auth login -p https -w
        if ($LASTEXITCODE -ne 0) { throw "gh auth login failed (exit $LASTEXITCODE)" }
        & gh auth setup-git
        if ($LASTEXITCODE -ne 0) { throw "gh auth setup-git failed (exit $LASTEXITCODE)" }
    }
}

# Phase 3: Repo Clone / Sync
Run-Phase -PhaseId "phase3_repo" -PhaseName "Repository Clone & Backup Hook" -BudgetSec 180 -Body {
    if ($SkipClone) {
        Write-Output "  [SKIP] repo clone skipped (-SkipClone)"
        return
    }
    if (Test-Path (Join-Path $TargetDir ".git")) {
        Write-Output ("  [OK] repository already exists at {0}" -f $TargetDir)
        Invoke-StepCommand -Label "git-fetch" -DisplayCmd "git -C $TargetDir fetch origin $($manifest.repo.default_branch)" -Action {
            & git -C $TargetDir fetch origin $manifest.repo.default_branch
            if ($LASTEXITCODE -ne 0) { throw "git fetch failed (exit $LASTEXITCODE)" }
        }
        return
    }
    $cloneCmd = "gh repo clone $($manifest.repo.slug) $TargetDir"
    Invoke-StepCommand -Label "repo-clone" -DisplayCmd $cloneCmd -Action {
        $parent = Split-Path -Parent $TargetDir
        if (-not [string]::IsNullOrWhiteSpace($parent) -and -not (Test-Path $parent)) {
            New-Item -ItemType Directory -Force -Path $parent | Out-Null
        }
        & gh repo clone $manifest.repo.slug $TargetDir
        if ($LASTEXITCODE -ne 0) { throw "gh repo clone failed (exit $LASTEXITCODE)" }
    }
}

# Phase 4: Dependency Hydration
Run-Phase -PhaseId "phase4_deps" -PhaseName "Dependency Hydration (pnpm + uv locked)" -BudgetSec 420 -Body {
    if ($SkipDeps) {
        Write-Output "  [SKIP] dependency hydration skipped (-SkipDeps)"
        return
    }
    Invoke-StepCommand -Label "pnpm-install" -DisplayCmd "pnpm --dir $TargetDir install --frozen-lockfile --config.strictDepBuilds=false" -Action {
        & pnpm --dir $TargetDir install --frozen-lockfile --config.strictDepBuilds=false
        if ($LASTEXITCODE -ne 0) { throw "pnpm install --frozen-lockfile failed (exit $LASTEXITCODE)" }
    }

    Invoke-StepCommand -Label "pnpm-build" -DisplayCmd "pnpm --dir $TargetDir run build" -Action {
        & pnpm --dir $TargetDir run build
        if ($LASTEXITCODE -ne 0) { throw "pnpm run build failed (exit $LASTEXITCODE)" }
    }

    $pyDir = Join-Path $TargetDir "python"
    Invoke-StepCommand -Label "uv-sync" -DisplayCmd "uv --directory $pyDir sync --locked" -Action {
        & uv --directory $pyDir sync --locked
        if ($LASTEXITCODE -ne 0) { throw "uv sync --locked failed (exit $LASTEXITCODE)" }
    }
}

# Phase 5: Verification
Run-Phase -PhaseId "phase5_verify" -PhaseName "Environment & Smoke Verification" -BudgetSec 180 -Body {
    if ($SkipVerify) {
        Write-Output "  [SKIP] verify skipped (-SkipVerify)"
        return
    }
    $verifyScript = Join-Path $ScriptDir "verify_pc_env.ps1"
    $smokeFlag = if ($RunSmokeTests) { " -RunSmokeTests" } else { "" }
    Invoke-StepCommand -Label "verify" -DisplayCmd "powershell -File $verifyScript -ManifestPath $ManifestPath -RepoPath $TargetDir$smokeFlag" -Action {
        $vArgs = @{
            ManifestPath = $ManifestPath
            RepoPath     = $TargetDir
        }
        if ($SkipAuth) { $vArgs["SkipAuthCheck"] = $true }
        if ($RunSmokeTests) { $vArgs["RunSmokeTests"] = $true }
        & $verifyScript @vArgs
        if ($LASTEXITCODE -ne 0) { throw "verify_pc_env.ps1 failed (exit $LASTEXITCODE)" }
    }
}

$totalSw.Stop()
$totalSec = [math]::Round($totalSw.Elapsed.TotalSeconds, 3)
$withinBudget = ($totalSec -le [double]$manifest.budget_seconds)

$summary = [pscustomobject]@{
    schema          = "usir.pc_rebuild_run/1"
    timestamp_utc   = (Get-Date).ToUniversalTime().ToString("o")
    dry_run         = [bool]$DryRun
    target_dir      = $TargetDir
    elapsed_seconds = $totalSec
    budget_seconds  = [int]$manifest.budget_seconds
    within_budget   = $withinBudget
    phases          = $phaseResults
}

if (-not [string]::IsNullOrWhiteSpace($JsonReportPath)) {
    $parentDir = Split-Path -Parent $JsonReportPath
    if (-not [string]::IsNullOrWhiteSpace($parentDir) -and -not (Test-Path $parentDir)) {
        New-Item -ItemType Directory -Force -Path $parentDir | Out-Null
    }
    $jsonText = $summary | ConvertTo-Json -Depth 6
    [System.IO.File]::WriteAllText($JsonReportPath, $jsonText, [System.Text.UTF8Encoding]::new($false))
}

Write-Output ("=== DONE: dry_run={0} elapsed={1:N2}s budget={2}s within_budget={3} ===" -f [bool]$DryRun, $totalSec, $manifest.budget_seconds, $withinBudget)
if ($withinBudget) { exit 0 } else { exit 1 }
