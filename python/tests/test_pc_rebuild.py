"""Verification tests for the 30-minute Windows PC rebuild kit (DEV-97)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
REBUILD_DIR = REPO_ROOT / "scripts" / "pc_rebuild"
MANIFEST_PATH = REBUILD_DIR / "manifest.json"
REBUILD_SCRIPT = REBUILD_DIR / "rebuild_pc.ps1"
VERIFY_SCRIPT = REBUILD_DIR / "verify_pc_env.ps1"
RUNBOOK_PATH = REPO_ROOT / "docs" / "runbooks" / "pc_rebuild_30m.md"

POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")


def test_manifest_and_runbook_exist_and_budget_within_30m() -> None:
    assert MANIFEST_PATH.is_file(), "manifest.json must exist"
    assert REBUILD_SCRIPT.is_file(), "rebuild_pc.ps1 must exist"
    assert VERIFY_SCRIPT.is_file(), "verify_pc_env.ps1 must exist"
    assert RUNBOOK_PATH.is_file(), "pc_rebuild_30m.md runbook must exist"

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["schema"] == "usir.pc_rebuild_manifest/1"
    assert manifest["budget_seconds"] == 1800

    phase_sum = sum(int(p["budget_seconds"]) for p in manifest["phases"])
    assert 0 < phase_sum < manifest["budget_seconds"], (
        f"Phase sum ({phase_sum}s) must leave positive buffer under 1800s"
    )
    assert len(manifest["phases"]) == 6


def test_manifest_versions_match_repo_engines() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    pkg_json = json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))
    pyproject_text = (REPO_ROOT / "python" / "pyproject.toml").read_text(encoding="utf-8")

    # Node >=24 <25
    assert pkg_json["engines"]["node"] == ">=24 <25"
    node_pkg = next(p for p in manifest["winget_packages"] if p["command"] == "node")
    assert node_pkg["min_version"] == "24.0.0"
    assert node_pkg["max_version_exclusive"] == "25.0.0"

    # pnpm 12.8.1 (>=12 <13)
    assert pkg_json["packageManager"] == f"pnpm@{manifest['pnpm']['exact_version']}"
    assert pkg_json["engines"]["pnpm"] == ">=12 <13"
    assert manifest["pnpm"]["min_version"] == "12.0.0"
    assert manifest["pnpm"]["max_version_exclusive"] == "13.0.0"

    # Python >=3.11
    assert 'requires-python = ">=3.11"' in pyproject_text
    py_pkg = next(p for p in manifest["winget_packages"] if p["command"] == "python")
    assert py_pkg["min_version"] == "3.11.0"


@pytest.mark.skipif(sys.platform != "win32" or POWERSHELL is None, reason="Windows PowerShell required")
def test_powershell_scripts_syntax_valid() -> None:
    for script in (REBUILD_SCRIPT, VERIFY_SCRIPT):
        cmd = [
            POWERSHELL,
            "-NoProfile",
            "-Command",
            (
                "$tokens = $null; $errors = $null; "
                f"[void][System.Management.Automation.Language.Parser]::ParseFile('{script}', [ref]$tokens, [ref]$errors); "
                "if ($errors.Count -gt 0) { $errors | ForEach-Object { Write-Error $_.Message }; exit 1 }"
            ),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        assert res.returncode == 0, f"Syntax error in {script.name}: {res.stderr}"


@pytest.mark.skipif(sys.platform != "win32" or POWERSHELL is None, reason="Windows PowerShell required")
def test_rebuild_dry_run_produces_valid_json_report(tmp_path: Path) -> None:
    report_path = tmp_path / "rebuild_dryrun.json"
    cmd = [
        POWERSHELL,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(REBUILD_SCRIPT),
        "-DryRun",
        "-TargetDir",
        str(REPO_ROOT),
        "-JsonReportPath",
        str(report_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, f"DryRun failed: {res.stdout}\n{res.stderr}"
    assert report_path.is_file()

    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["schema"] == "usir.pc_rebuild_run/1"
    assert data["dry_run"] is True
    assert data["within_budget"] is True
    assert len(data["phases"]) == 6
    assert all(p["status"] == "ok" for p in data["phases"])
    # Ensure no leaked bare phase return strings in stdout
    stdout_lines = [line.strip() for line in res.stdout.splitlines()]
    for leaked in ("toolchain_checked", "already_authed", "hydrated", "verified"):
        assert leaked not in stdout_lines, f"Unexpected leaked return token in stdout: {leaked}"


@pytest.mark.skipif(sys.platform != "win32" or POWERSHELL is None, reason="Windows PowerShell required")
def test_rebuild_live_preflight_and_verify_surface_output(tmp_path: Path) -> None:
    report_path = tmp_path / "rebuild_live.json"
    cmd = [
        POWERSHELL,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(REBUILD_SCRIPT),
        "-TargetDir",
        str(REPO_ROOT),
        "-SkipWinget",
        "-SkipAuth",
        "-SkipClone",
        "-SkipDeps",
        "-JsonReportPath",
        str(report_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, f"Live preflight+verify failed: {res.stdout}\n{res.stderr}"
    assert "HTTPS tcp://github.com:443 reachable" in res.stdout
    assert "PC Rebuild Verify: ok=True" in res.stdout
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["dry_run"] is False
    assert data["within_budget"] is True
    assert all(p["status"] == "ok" for p in data["phases"])


@pytest.mark.skipif(sys.platform != "win32" or POWERSHELL is None, reason="Windows PowerShell required")
def test_verify_pc_env_passes_on_current_machine_and_fails_on_impossible_manifest(tmp_path: Path) -> None:
    # Positive test against real manifest
    ok_json = tmp_path / "verify_ok.json"
    cmd_ok = [
        POWERSHELL,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(VERIFY_SCRIPT),
        "-RepoPath",
        str(REPO_ROOT),
        "-SkipAuthCheck",
        "-JsonOut",
        str(ok_json),
    ]
    res_ok = subprocess.run(cmd_ok, capture_output=True, text=True, timeout=60)
    assert res_ok.returncode == 0, f"verify_pc_env failed: {res_ok.stdout}\n{res_ok.stderr}"
    ok_data = json.loads(ok_json.read_text(encoding="utf-8"))
    assert ok_data["ok"] is True
    assert ok_data["required_passed"] == ok_data["required_total"]

    # Negative test: impossible Node min_version must fail with non-zero exit
    bad_manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for pkg in bad_manifest["winget_packages"]:
        if pkg["command"] == "node":
            pkg["min_version"] = "99.0.0"
            pkg["max_version_exclusive"] = "100.0.0"
    bad_manifest_path = tmp_path / "bad_manifest.json"
    bad_manifest_path.write_text(json.dumps(bad_manifest), encoding="utf-8")

    bad_json = tmp_path / "verify_bad.json"
    cmd_bad = [
        POWERSHELL,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(VERIFY_SCRIPT),
        "-ManifestPath",
        str(bad_manifest_path),
        "-RepoPath",
        str(REPO_ROOT),
        "-SkipAuthCheck",
        "-JsonOut",
        str(bad_json),
    ]
    res_bad = subprocess.run(cmd_bad, capture_output=True, text=True, timeout=60)
    assert res_bad.returncode == 1, "verify_pc_env must fail when node constraint is unmet"
    bad_data = json.loads(bad_json.read_text(encoding="utf-8"))
    assert bad_data["ok"] is False
    node_check = next(c for c in bad_data["checks"] if c["name"] == "tool:node")
    assert node_check["passed"] is False


@pytest.mark.skipif(sys.platform != "win32" or POWERSHELL is None, reason="Windows PowerShell required")
def test_rebuild_phase1_detects_out_of_bounds_version_in_dry_run(tmp_path: Path) -> None:
    bad_manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for pkg in bad_manifest["winget_packages"]:
        if pkg["command"] == "node":
            pkg["min_version"] = "99.0.0"
            pkg["max_version_exclusive"] = "100.0.0"
    bad_manifest["pnpm"]["min_version"] = "99.0.0"
    bad_manifest["pnpm"]["max_version_exclusive"] = "100.0.0"
    bad_manifest_path = tmp_path / "oob_manifest.json"
    bad_manifest_path.write_text(json.dumps(bad_manifest), encoding="utf-8")

    report_path = tmp_path / "oob_dryrun.json"
    cmd = [
        POWERSHELL,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(REBUILD_SCRIPT),
        "-ManifestPath",
        str(bad_manifest_path),
        "-DryRun",
        "-TargetDir",
        str(REPO_ROOT),
        "-JsonReportPath",
        str(report_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, f"OOB DryRun failed: {res.stdout}\n{res.stderr}"
    assert "[WARN] node " in res.stdout
    assert "[DRY-RUN] winget:OpenJS.NodeJS.24" in res.stdout
    assert "[WARN] pnpm " in res.stdout
    assert "[DRY-RUN] pnpm: npm install -g pnpm@" in res.stdout


@pytest.mark.skipif(sys.platform != "win32" or POWERSHELL is None, reason="Windows PowerShell required")
def test_rebuild_phase0_skip_network_check(tmp_path: Path) -> None:
    report_path = tmp_path / "skip_net.json"
    cmd = [
        POWERSHELL,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(REBUILD_SCRIPT),
        "-TargetDir",
        str(REPO_ROOT),
        "-SkipNetworkCheck",
        "-SkipWinget",
        "-SkipAuth",
        "-SkipClone",
        "-SkipDeps",
        "-JsonReportPath",
        str(report_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, f"SkipNetworkCheck failed: {res.stdout}\n{res.stderr}"
    assert "[SKIP] network check skipped (-SkipNetworkCheck)" in res.stdout
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["within_budget"] is True


@pytest.mark.skipif(sys.platform != "win32" or POWERSHELL is None, reason="Windows PowerShell required")
def test_rebuild_dry_run_includes_pnpm_build_step(tmp_path: Path) -> None:
    report_path = tmp_path / "build_dryrun.json"
    cmd = [
        POWERSHELL,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(REBUILD_SCRIPT),
        "-DryRun",
        "-TargetDir",
        str(REPO_ROOT),
        "-JsonReportPath",
        str(report_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, f"DryRun failed: {res.stdout}\n{res.stderr}"
    assert "[DRY-RUN] pnpm-build: pnpm --dir " in res.stdout
    assert " run build" in res.stdout


@pytest.mark.skipif(sys.platform != "win32" or POWERSHELL is None, reason="Windows PowerShell required")
def test_verify_pc_env_smoke_fails_when_ts_dist_missing(tmp_path: Path) -> None:
    fake_repo = tmp_path / "fake_repo"
    (fake_repo / "python").mkdir(parents=True)
    (fake_repo / "package.json").write_text("{}", encoding="utf-8")
    (fake_repo / "pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\n", encoding="utf-8")
    (fake_repo / "python" / "uv.lock").write_text("version = 1\n", encoding="utf-8")

    out_json = tmp_path / "verify_no_dist.json"
    cmd = [
        POWERSHELL,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(VERIFY_SCRIPT),
        "-RepoPath",
        str(fake_repo),
        "-SkipAuthCheck",
        "-RunSmokeTests",
        "-JsonOut",
        str(out_json),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert res.returncode == 1, "verify_pc_env -RunSmokeTests must fail when dist/index.js is missing"
    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert data["ok"] is False
    dist_check = next(c for c in data["checks"] if c["name"] == "repo:ts_dist")
    assert dist_check["passed"] is False

