#!/usr/bin/env python3
"""One-shot Local / CI Parity & Dependency Lock Diagnostic for USIR.

Zero third-party dependencies (stdlib only) so it runs in fresh worktrees
before ``pnpm install`` or ``uv sync``. Compares local toolchain, lockfiles,
workspace build artifacts, and environment settings against the repository's
pin files and ``.github/workflows/ci*.yml`` (read-only; never triggers CI).

Usage:
    python scripts/parity_diag.py
    python scripts/parity_diag.py --json
    python scripts/parity_diag.py --strict
    pnpm run diag:parity
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable


STATUS_PASS = "PASS"
STATUS_WARN = "WARN"
STATUS_FAIL = "FAIL"
STATUS_INFO = "INFO"


@dataclass
class CheckResult:
    id: str
    status: str
    summary: str
    local: str = ""
    expected: str = ""
    remediation: str = ""


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _run_cmd(
    argv: list[str],
    cwd: Path,
    timeout: int = 15,
) -> tuple[int, str, str]:
    exe = shutil.which(argv[0])
    if exe is None:
        return 127, "", f"command not found: {argv[0]}"
    try:
        proc = subprocess.run(
            [exe, *argv[1:]],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout after {timeout}s"
    except OSError as exc:
        return 126, "", str(exc)


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _extract_version_tuple(raw: str) -> tuple[int, ...] | None:
    match = re.search(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?", raw)
    if not match:
        return None
    return tuple(int(part) for part in match.groups() if part is not None)


def _parse_ci_targets(repo_root: Path) -> dict[str, Any]:
    targets: dict[str, Any] = {
        "node_version": None,
        "pnpm_version": None,
        "ci_python_version": None,
        "ci_heavy_python_version": None,
        "ci_skip_latency": None,
        "ci_os": None,
        "ci_heavy_ignored_tests": [],
    }
    ci_text = _read_text(repo_root / ".github" / "workflows" / "ci.yml") or ""
    heavy_text = _read_text(repo_root / ".github" / "workflows" / "ci-heavy.yml") or ""

    m_node = re.search(r"node-version:\s*['\"]?([0-9.]+)['\"]?", ci_text)
    if m_node:
        targets["node_version"] = m_node.group(1)

    m_pnpm = re.search(
        r"pnpm/action-setup@[^\n]+\n(?:\s+with:\s*\n)?(?:\s+[^\n]+\n)*?\s+version:\s*['\"]?([0-9.]+)['\"]?",
        ci_text,
    )
    if m_pnpm:
        targets["pnpm_version"] = m_pnpm.group(1)

    m_py = re.search(r"python-version:\s*['\"]?([0-9.]+)['\"]?", ci_text)
    if m_py:
        targets["ci_python_version"] = m_py.group(1)

    m_hpy = re.search(r"python-version:\s*['\"]?([0-9.]+)['\"]?", heavy_text)
    if m_hpy:
        targets["ci_heavy_python_version"] = m_hpy.group(1)

    m_lat = re.search(r"USIR_SKIP_LATENCY:\s*['\"]?([^'\"\s]+)['\"]?", ci_text)
    if m_lat:
        targets["ci_skip_latency"] = m_lat.group(1)

    m_os = re.search(r"runs-on:\s*([^\s#]+)", ci_text)
    if m_os:
        targets["ci_os"] = m_os.group(1)

    targets["ci_heavy_ignored_tests"] = re.findall(r"--ignore=([^\s]+)", heavy_text)
    return targets


def _parse_pnpm_lock_importers(lock_text: str) -> dict[str, dict[str, dict[str, str]]]:
    """Minimal indentation parser for pnpm-lock.yaml v9 importers specifiers."""
    importers: dict[str, dict[str, dict[str, str]]] = {}
    in_importers = False
    cur_importer: str | None = None
    cur_section: str | None = None
    cur_pkg: str | None = None

    for raw_line in lock_text.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        stripped = raw_line.strip()

        if indent == 0:
            if stripped == "importers:":
                in_importers = True
                cur_importer = cur_section = cur_pkg = None
            else:
                in_importers = False
            continue

        if not in_importers:
            continue

        if indent == 2 and stripped.endswith(":"):
            cur_importer = stripped[:-1].strip("'\"")
            importers.setdefault(cur_importer, {})
            cur_section = cur_pkg = None
        elif indent == 4 and stripped.endswith(":") and cur_importer is not None:
            cur_section = stripped[:-1].strip("'\"")
            importers[cur_importer].setdefault(cur_section, {})
            cur_pkg = None
        elif indent == 6 and stripped.endswith(":") and cur_importer and cur_section:
            cur_pkg = stripped[:-1].strip("'\"")
        elif indent == 8 and cur_importer and cur_section and cur_pkg:
            if stripped.startswith("specifier:"):
                spec = stripped.split(":", 1)[1].strip().strip("'\"")
                importers[cur_importer][cur_section][cur_pkg] = spec

    return importers


def _parse_pyvenv_version(pyvenv_cfg: Path) -> str | None:
    text = _read_text(pyvenv_cfg)
    if not text:
        return None
    for key in ("version_info", "version"):
        m = re.search(rf"^{key}\s*=\s*(.+)$", text, flags=re.MULTILINE)
        if m:
            ver = _extract_version_tuple(m.group(1))
            if ver:
                return ".".join(str(x) for x in ver)
    return None


def _check_node_version(
    repo_root: Path,
    ci: dict[str, Any],
    runner: Callable[[list[str], Path], tuple[int, str, str]],
) -> CheckResult:
    pin = (_read_text(repo_root / ".node-version") or "").strip()
    ci_node = ci.get("node_version") or ""
    rc, out, err = runner(["node", "-v"], repo_root)
    local_ver = out.splitlines()[0] if rc == 0 and out else f"missing ({err})"

    local_t = _extract_version_tuple(local_ver)
    pin_t = _extract_version_tuple(pin)
    ci_t = _extract_version_tuple(ci_node)

    if not pin_t:
        return CheckResult(
            id="node.version",
            status=STATUS_FAIL,
            summary=".node-version pin file is missing or invalid",
            local=local_ver,
            expected=f"ci={ci_node or 'unknown'}",
            remediation="Create .node-version matching .github/workflows/ci.yml node-version.",
        )

    if ci_t and pin_t[0] != ci_t[0]:
        return CheckResult(
            id="node.version",
            status=STATUS_FAIL,
            summary=".node-version disagrees with ci.yml node-version",
            local=f"pin={pin}, local={local_ver}",
            expected=f"ci={ci_node}",
            remediation="Align .node-version and .github/workflows/ci.yml node-version.",
        )

    if not local_t:
        return CheckResult(
            id="node.version",
            status=STATUS_FAIL,
            summary="node executable not available",
            local=local_ver,
            expected=f"major={pin_t[0]}",
            remediation=f"Install Node.js {pin_t[0]}.x.",
        )

    if local_t[0] != pin_t[0]:
        return CheckResult(
            id="node.version",
            status=STATUS_FAIL,
            summary=f"Node major mismatch (local {local_t[0]} != pinned {pin_t[0]})",
            local=local_ver,
            expected=f"pin={pin}, ci={ci_node}",
            remediation=f"Switch local Node.js to v{pin_t[0]}.x.",
        )

    return CheckResult(
        id="node.version",
        status=STATUS_PASS,
        summary=f"Node major {local_t[0]} matches .node-version and ci.yml",
        local=local_ver,
        expected=f"pin={pin}, ci={ci_node}",
    )


def _check_pnpm_version(
    repo_root: Path,
    ci: dict[str, Any],
    pkg_json: dict[str, Any],
    runner: Callable[[list[str], Path], tuple[int, str, str]],
) -> CheckResult:
    pkg_mgr = str(pkg_json.get("packageManager", ""))
    ci_pnpm = ci.get("pnpm_version") or ""
    rc, out, err = runner(["pnpm", "-v"], repo_root)
    local_ver = out.splitlines()[0] if rc == 0 and out else f"missing ({err})"

    local_t = _extract_version_tuple(local_ver)
    pm_t = _extract_version_tuple(pkg_mgr) if pkg_mgr.startswith("pnpm@") else None
    ci_t = _extract_version_tuple(ci_pnpm)

    if not pm_t:
        return CheckResult(
            id="pnpm.version",
            status=STATUS_FAIL,
            summary="package.json packageManager is missing or not pnpm@<ver>",
            local=local_ver,
            expected=f"ci={ci_pnpm or 'unknown'}",
            remediation='Set "packageManager": "pnpm@12.x.y" in root package.json.',
        )

    if ci_t and pm_t[0] != ci_t[0]:
        return CheckResult(
            id="pnpm.version",
            status=STATUS_FAIL,
            summary="packageManager major disagrees with ci.yml pnpm version",
            local=f"packageManager={pkg_mgr}",
            expected=f"ci={ci_pnpm}",
            remediation="Align packageManager in package.json with ci.yml pnpm/action-setup version.",
        )

    if not local_t:
        return CheckResult(
            id="pnpm.version",
            status=STATUS_FAIL,
            summary="pnpm executable not available",
            local=local_ver,
            expected=f"packageManager={pkg_mgr}",
            remediation=f"Install pnpm {pm_t[0]}.x (e.g. corepack enable).",
        )

    if local_t[0] != pm_t[0]:
        return CheckResult(
            id="pnpm.version",
            status=STATUS_FAIL,
            summary=f"pnpm major mismatch (local {local_t[0]} != pinned {pm_t[0]})",
            local=local_ver,
            expected=f"packageManager={pkg_mgr}, ci={ci_pnpm}",
            remediation=f"Use pnpm {pm_t[0]}.x matching {pkg_mgr}.",
        )

    if local_t != pm_t:
        return CheckResult(
            id="pnpm.version",
            status=STATUS_WARN,
            summary=f"pnpm major {local_t[0]} matches, patch/minor differs ({local_ver} vs {pkg_mgr})",
            local=local_ver,
            expected=f"packageManager={pkg_mgr}, ci={ci_pnpm}",
            remediation="Run corepack prepare or align pnpm version if lockfile format changes.",
        )

    return CheckResult(
        id="pnpm.version",
        status=STATUS_PASS,
        summary=f"pnpm {local_ver} matches packageManager and ci.yml",
        local=local_ver,
        expected=f"packageManager={pkg_mgr}, ci={ci_pnpm}",
    )


def _check_python_version(
    repo_root: Path,
    ci: dict[str, Any],
    runner: Callable[[list[str], Path], tuple[int, str, str]],
) -> CheckResult:
    pin = (_read_text(repo_root / "python" / ".python-version") or "").strip()
    ci_py = ci.get("ci_python_version") or ""
    heavy_py = ci.get("ci_heavy_python_version") or ""

    pin_t = _extract_version_tuple(pin)
    ci_t = _extract_version_tuple(ci_py)
    heavy_t = _extract_version_tuple(heavy_py)

    if not pin_t or len(pin_t) < 2:
        return CheckResult(
            id="python.version",
            status=STATUS_FAIL,
            summary="python/.python-version is missing or invalid",
            local=pin or "missing",
            expected=f"ci={ci_py}, ci-heavy={heavy_py}",
            remediation="Create python/.python-version with '3.12' so uv pins the CI Python minor.",
        )

    if (ci_t and pin_t[:2] != ci_t[:2]) or (heavy_t and pin_t[:2] != heavy_t[:2]):
        return CheckResult(
            id="python.version",
            status=STATUS_FAIL,
            summary="python/.python-version disagrees with CI workflows",
            local=f"pin={pin}",
            expected=f"ci={ci_py}, ci-heavy={heavy_py}",
            remediation="Align python/.python-version with ci.yml and ci-heavy.yml python-version.",
        )

    rc, out, err = runner(["python", "--version"], repo_root)
    local_py_raw = (out or err).splitlines()[0] if rc == 0 else f"missing ({err})"
    local_t = _extract_version_tuple(local_py_raw)
    if not local_t or len(local_t) < 2:
        return CheckResult(
            id="python.version",
            status=STATUS_WARN,
            summary="System python not found (uv may still manage Python)",
            local=local_py_raw,
            expected=f"pin={pin}, ci={ci_py}",
            remediation="Ensure uv can resolve Python 3.12 via uv python find 3.12.",
        )

    if local_t[:2] != pin_t[:2]:
        return CheckResult(
            id="python.version",
            status=STATUS_WARN,
            summary=f"System python {local_t[0]}.{local_t[1]} differs from pinned {pin}",
            local=local_py_raw,
            expected=f"pin={pin}, ci={ci_py}",
            remediation="Use uv run --locked (which respects python/.python-version).",
        )

    return CheckResult(
        id="python.version",
        status=STATUS_PASS,
        summary=f"Python {local_t[0]}.{local_t[1]} matches python/.python-version and CI",
        local=local_py_raw,
        expected=f"pin={pin}, ci={ci_py}",
    )


def _check_pnpm_lockfile(repo_root: Path) -> CheckResult:
    lock_path = repo_root / "pnpm-lock.yaml"
    lock_text = _read_text(lock_path)
    if lock_text is None:
        return CheckResult(
            id="pnpm.lockfile",
            status=STATUS_FAIL,
            summary="pnpm-lock.yaml is missing",
            local="missing",
            expected="present and synced with workspace package.json",
            remediation="Restore pnpm-lock.yaml from git or run pnpm install.",
        )

    importers = _parse_pnpm_lock_importers(lock_text)
    pkg_files: list[tuple[str, Path]] = [(".", repo_root / "package.json")]
    packages_dir = repo_root / "packages"
    if packages_dir.is_dir():
        for child in sorted(packages_dir.iterdir()):
            pj = child / "package.json"
            if pj.is_file():
                pkg_files.append((f"packages/{child.name}", pj))

    mismatches: list[str] = []
    for imp_key, pj_path in pkg_files:
        raw = _read_text(pj_path)
        if raw is None:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            mismatches.append(f"{imp_key}: invalid JSON ({exc})")
            continue
        lock_imp = importers.get(imp_key, {})
        for sec in ("dependencies", "devDependencies", "optionalDependencies"):
            declared = data.get(sec, {})
            locked = lock_imp.get(sec, {})
            for name, spec in declared.items():
                if locked.get(name) != spec:
                    mismatches.append(
                        f"{imp_key} {sec}.{name}: manifest={spec!r} lock={locked.get(name)!r}"
                    )
            for name in locked:
                if name not in declared:
                    mismatches.append(
                        f"{imp_key} {sec}.{name}: present in lockfile only"
                    )

    if mismatches:
        sample = "; ".join(mismatches[:4])
        extra = f" (+{len(mismatches) - 4} more)" if len(mismatches) > 4 else ""
        return CheckResult(
            id="pnpm.lockfile",
            status=STATUS_FAIL,
            summary=f"pnpm-lock.yaml out of sync ({len(mismatches)} drift(s)): {sample}{extra}",
            local=f"{len(mismatches)} mismatches",
            expected="0 specifier mismatches",
            remediation="Run pnpm install --lockfile-only and commit updated pnpm-lock.yaml.",
        )

    return CheckResult(
        id="pnpm.lockfile",
        status=STATUS_PASS,
        summary=f"pnpm-lock.yaml matches all {len(pkg_files)} workspace manifests",
        local=f"{len(pkg_files)} manifests checked",
        expected="0 specifier mismatches",
    )


def _check_uv_lockfile(
    repo_root: Path,
    runner: Callable[[list[str], Path], tuple[int, str, str]],
) -> CheckResult:
    uv_lock = repo_root / "python" / "uv.lock"
    if not uv_lock.is_file():
        return CheckResult(
            id="uv.lockfile",
            status=STATUS_FAIL,
            summary="python/uv.lock is missing",
            local="missing",
            expected="present and locked",
            remediation="Restore python/uv.lock or run uv lock --project python.",
        )

    pin = (_read_text(repo_root / "python" / ".python-version") or "").strip()
    pin_t = _extract_version_tuple(pin)
    rc, out, err = runner(
        ["uv", "lock", "--check", "--offline", "--project", str(repo_root / "python")],
        repo_root,
    )
    combined = "\n".join(x for x in (out, err) if x)
    if rc != 0:
        first_line = combined.splitlines()[0] if combined else f"exit={rc}"
        return CheckResult(
            id="uv.lockfile",
            status=STATUS_FAIL,
            summary=f"uv lock --check --offline failed: {first_line}",
            local=first_line,
            expected="exit=0",
            remediation="Run uv lock --project python and inspect diff.",
        )

    m_using = re.search(r"Using CPython (\d+\.\d+(?:\.\d+)?)", combined)
    used_py = m_using.group(1) if m_using else "unknown"
    used_t = _extract_version_tuple(used_py)
    if pin_t and used_t and len(pin_t) >= 2 and len(used_t) >= 2 and used_t[:2] != pin_t[:2]:
        return CheckResult(
            id="uv.lockfile",
            status=STATUS_FAIL,
            summary=f"uv resolved CPython {used_py} instead of pinned {pin}",
            local=f"CPython {used_py}",
            expected=f"CPython {pin}.x",
            remediation="Ensure python/.python-version is set and Python 3.12 is installed for uv.",
        )

    return CheckResult(
        id="uv.lockfile",
        status=STATUS_PASS,
        summary=f"python/uv.lock verified offline (CPython {used_py})",
        local=f"CPython {used_py}",
        expected=f"locked (pin={pin or 'unset'})",
    )


def _check_workspace_readiness(repo_root: Path) -> list[CheckResult]:
    results: list[CheckResult] = []

    # 1. node_modules
    if (repo_root / "node_modules").is_dir():
        results.append(
            CheckResult(
                id="workspace.node_modules",
                status=STATUS_PASS,
                summary="node_modules directory present",
                local="present",
                expected="present",
            )
        )
    else:
        results.append(
            CheckResult(
                id="workspace.node_modules",
                status=STATUS_WARN,
                summary="node_modules missing (fresh worktree / clone)",
                local="missing",
                expected="installed",
                remediation="Run: pnpm install --frozen-lockfile --config.strict-dep-builds=false",
            )
        )

    # 2. packages/*/dist
    packages_dir = repo_root / "packages"
    missing_dist: list[str] = []
    pkg_count = 0
    if packages_dir.is_dir():
        for child in sorted(packages_dir.iterdir()):
            if (child / "package.json").is_file():
                pkg_count += 1
                if not (child / "dist" / "index.js").is_file():
                    missing_dist.append(child.name)

    if missing_dist:
        results.append(
            CheckResult(
                id="workspace.dist",
                status=STATUS_WARN,
                summary=f"Missing dist/index.js in {len(missing_dist)}/{pkg_count} packages: {', '.join(missing_dist)}",
                local=f"missing: {', '.join(missing_dist)}",
                expected="all packages built",
                remediation="Run: pnpm -r run build",
            )
        )
    else:
        results.append(
            CheckResult(
                id="workspace.dist",
                status=STATUS_PASS,
                summary=f"All {pkg_count} workspace packages have dist/index.js",
                local=f"{pkg_count}/{pkg_count} built",
                expected="all packages built",
            )
        )

    # 3. python/.venv and its Python minor version
    pyvenv_cfg = repo_root / "python" / ".venv" / "pyvenv.cfg"
    pin = (_read_text(repo_root / "python" / ".python-version") or "").strip()
    pin_t = _extract_version_tuple(pin)
    if not pyvenv_cfg.is_file():
        results.append(
            CheckResult(
                id="workspace.python_venv",
                status=STATUS_WARN,
                summary="python/.venv missing (usir-forge.test.ts and pytest require it)",
                local="missing",
                expected=f"Python {pin or '3.12'} venv",
                remediation="Run: uv sync --locked --project python",
            )
        )
    else:
        venv_ver = _parse_pyvenv_version(pyvenv_cfg) or "unknown"
        venv_t = _extract_version_tuple(venv_ver)
        if pin_t and venv_t and len(pin_t) >= 2 and len(venv_t) >= 2 and venv_t[:2] != pin_t[:2]:
            results.append(
                CheckResult(
                    id="workspace.python_venv",
                    status=STATUS_FAIL,
                    summary=f"python/.venv uses Python {venv_ver}, expected {pin}.x",
                    local=f"Python {venv_ver}",
                    expected=f"Python {pin}.x",
                    remediation="Recreate venv: uv sync --locked --project python --python 3.12",
                )
            )
        else:
            results.append(
                CheckResult(
                    id="workspace.python_venv",
                    status=STATUS_PASS,
                    summary=f"python/.venv present (Python {venv_ver})",
                    local=f"Python {venv_ver}",
                    expected=f"Python {pin or '3.12'}.x",
                )
            )

    return results


def _check_scripts_locked_parity(repo_root: Path, pkg_json: dict[str, Any]) -> CheckResult:
    issues: list[str] = []
    test_py = str(pkg_json.get("scripts", {}).get("test:py", ""))
    if "uv run" in test_py and "--locked" not in test_py:
        issues.append("package.json scripts.test:py omits --locked")

    harness_text = _read_text(repo_root / "scripts" / "harness.py") or ""
    if "uv run" in harness_text and "--locked" not in harness_text:
        issues.append("scripts/harness.py omits --locked")

    if issues:
        return CheckResult(
            id="scripts.locked_parity",
            status=STATUS_FAIL,
            summary="; ".join(issues),
            local="unlocked uv run",
            expected="uv run --locked",
            remediation="Add --locked to uv run commands to match ci-heavy.yml.",
        )

    return CheckResult(
        id="scripts.locked_parity",
        status=STATUS_PASS,
        summary="package.json test:py and scripts/harness.py enforce uv run --locked",
        local="uv run --locked",
        expected="uv run --locked",
    )


def _check_ci_env_diffs(
    repo_root: Path,
    ci: dict[str, Any],
    runner: Callable[[list[str], Path], tuple[int, str, str]],
) -> list[CheckResult]:
    results: list[CheckResult] = []

    # Platform diff
    local_os = f"{platform.system()} ({sys.platform})"
    ci_os = ci.get("ci_os") or "ubuntu-latest"
    results.append(
        CheckResult(
            id="env.platform",
            status=STATUS_INFO,
            summary=f"OS diff: local={local_os} vs CI={ci_os}",
            local=local_os,
            expected=ci_os,
        )
    )

    # USIR_SKIP_LATENCY
    local_lat = os.environ.get("USIR_SKIP_LATENCY", "<unset>")
    ci_lat = ci.get("ci_skip_latency") or "<unset>"
    results.append(
        CheckResult(
            id="env.usir_skip_latency",
            status=STATUS_INFO,
            summary=f"USIR_SKIP_LATENCY: local={local_lat} vs CI={ci_lat}",
            local=local_lat,
            expected=ci_lat,
        )
    )

    # data/ sparse checkout diff
    has_data = (repo_root / "data").is_dir()
    has_aozora = (repo_root / "data" / "aozora_cache").is_dir()
    ignored_count = len(ci.get("ci_heavy_ignored_tests") or [])
    results.append(
        CheckResult(
            id="env.data_dir",
            status=STATUS_INFO,
            summary=(
                f"data/={'present' if has_data else 'absent'}, "
                f"aozora_cache={'present' if has_aozora else 'absent'} "
                f"(CI excludes data/ and ignores {ignored_count} tests/v5 files)"
            ),
            local=f"data={has_data}, aozora_cache={has_aozora}",
            expected=f"CI sparse-checkout excludes data/ ({ignored_count} ignored)",
        )
    )

    # Git shallow clone check (ci-heavy requires fetch-depth: 0)
    rc, out, _ = runner(["git", "rev-parse", "--is-shallow-repository"], repo_root)
    if rc == 0 and out.strip() == "true":
        results.append(
            CheckResult(
                id="env.git_history",
                status=STATUS_WARN,
                summary="Shallow git clone detected; answers_rejudge tests require full history",
                local="shallow=true",
                expected="shallow=false (fetch-depth: 0)",
                remediation="Run: git fetch --unshallow",
            )
        )
    elif rc == 0:
        results.append(
            CheckResult(
                id="env.git_history",
                status=STATUS_PASS,
                summary="Full git history available (matches ci-heavy fetch-depth: 0)",
                local="shallow=false",
                expected="shallow=false",
            )
        )

    return results


def run_diagnostics(
    repo_root: Path,
    runner: Callable[[list[str], Path], tuple[int, str, str]] = _run_cmd,
) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    ci = _parse_ci_targets(repo_root)
    pkg_raw = _read_text(repo_root / "package.json") or "{}"
    try:
        pkg_json = json.loads(pkg_raw)
    except json.JSONDecodeError:
        pkg_json = {}

    checks: list[CheckResult] = [
        _check_node_version(repo_root, ci, runner),
        _check_pnpm_version(repo_root, ci, pkg_json, runner),
        _check_python_version(repo_root, ci, runner),
        _check_pnpm_lockfile(repo_root),
        _check_uv_lockfile(repo_root, runner),
        *_check_workspace_readiness(repo_root),
        _check_scripts_locked_parity(repo_root, pkg_json),
        *_check_ci_env_diffs(repo_root, ci, runner),
    ]

    counts = {
        "pass": sum(1 for c in checks if c.status == STATUS_PASS),
        "warn": sum(1 for c in checks if c.status == STATUS_WARN),
        "fail": sum(1 for c in checks if c.status == STATUS_FAIL),
        "info": sum(1 for c in checks if c.status == STATUS_INFO),
    }

    return {
        "repo_root": str(repo_root),
        "ci_targets": ci,
        "summary": {
            **counts,
            "ok": counts["fail"] == 0,
        },
        "checks": [asdict(c) for c in checks],
    }


def format_report(report: dict[str, Any]) -> str:
    lines: list[str] = []
    s = report["summary"]
    lines.append(
        f"USIR Local/CI Parity Diagnostic | PASS={s['pass']} WARN={s['warn']} FAIL={s['fail']} INFO={s['info']}"
    )
    lines.append("-" * 78)
    for chk in report["checks"]:
        lines.append(f"[{chk['status']:4s}] {chk['id']:<24s} {chk['summary']}")
        if chk.get("remediation") and chk["status"] in (STATUS_WARN, STATUS_FAIL):
            lines.append(f"       -> {chk['remediation']}")
    lines.append("-" * 78)
    lines.append("RESULT: OK" if s["ok"] else "RESULT: FAIL")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description="One-shot Local / CI Parity & Dependency Lock Diagnostic for USIR"
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root path (defaults to parent of scripts/)",
    )
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero on WARN as well as FAIL",
    )
    args = parser.parse_args(argv)

    report = run_diagnostics(args.repo_root)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_report(report))

    if report["summary"]["fail"] > 0:
        return 1
    if args.strict and report["summary"]["warn"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
