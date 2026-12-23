"""Tests for scripts/parity_diag.py (Local / CI Parity & Dependency Lock Diagnostic)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "scripts" / "parity_diag.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("parity_diag", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["parity_diag"] = mod
    spec.loader.exec_module(mod)
    return mod


def _make_clean_repo(tmp_path: Path) -> Path:
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "ci.yml").write_text(
        """name: CI
jobs:
  ts:
    runs-on: ubuntu-latest
    steps:
      - uses: pnpm/action-setup@v4
        with:
          version: 12
      - uses: actions/setup-node@v4
        with:
          node-version: 24
      - uses: astral-sh/setup-uv@v6
        with:
          python-version: '3.12'
      - name: Test
        env:
          USIR_SKIP_LATENCY: '1'
""",
        encoding="utf-8",
    )
    (tmp_path / ".github" / "workflows" / "ci-heavy.yml").write_text(
        """name: CI (heavy)
jobs:
  python:
    steps:
      - uses: astral-sh/setup-uv@v6
        with:
          python-version: '3.12'
      - name: Test
        run: uv run --locked pytest --ignore=tests/v5/test_a.py --ignore=tests/v5/test_b.py
""",
        encoding="utf-8",
    )
    (tmp_path / ".node-version").write_text("24\n", encoding="utf-8")
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "name": "sample",
                "packageManager": "pnpm@12.8.1",
                "scripts": {"test:py": "cd python && uv run --locked pytest"},
                "devDependencies": {"typescript": "^5.6.0"},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "pnpm-lock.yaml").write_text(
        """lockfileVersion: '9.0'

importers:

  .:
    devDependencies:
      typescript:
        specifier: ^5.6.0
        version: 5.9.3

  packages/core:
    dependencies:
      zod:
        specifier: ^3.23.8
        version: 3.25.76
""",
        encoding="utf-8",
    )
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "packages" / "core" / "dist").mkdir(parents=True)
    (tmp_path / "packages" / "core" / "package.json").write_text(
        json.dumps({"name": "core", "dependencies": {"zod": "^3.23.8"}}),
        encoding="utf-8",
    )
    (tmp_path / "packages" / "core" / "dist" / "index.js").write_text("", encoding="utf-8")

    (tmp_path / "python" / ".venv").mkdir(parents=True)
    (tmp_path / "python" / ".python-version").write_text("3.12\n", encoding="utf-8")
    (tmp_path / "python" / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    (tmp_path / "python" / ".venv" / "pyvenv.cfg").write_text(
        "version_info = 3.12.10\n", encoding="utf-8"
    )
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "harness.py").write_text(
        'cmd = "uv run --locked pytest"\n', encoding="utf-8"
    )
    return tmp_path


def _fake_runner_ok(argv: list[str], cwd: Path) -> tuple[int, str, str]:
    cmd = argv[0]
    if cmd == "node":
        return 0, "v24.19.0", ""
    if cmd == "pnpm":
        return 0, "12.8.1", ""
    if cmd == "python":
        return 0, "Python 3.12.10", ""
    if cmd == "uv":
        return 0, "", "Using CPython 3.12.10\nResolved 35 packages in 1ms"
    if cmd == "git":
        return 0, "false", ""
    return 127, "", f"unexpected: {argv}"


def test_clean_repo_passes(tmp_path: Path):
    mod = _load_module()
    repo = _make_clean_repo(tmp_path)
    report = mod.run_diagnostics(repo, runner=_fake_runner_ok)
    assert report["summary"]["ok"] is True
    assert report["summary"]["fail"] == 0
    assert report["summary"]["warn"] == 0
    assert report["ci_targets"]["ci_heavy_ignored_tests"] == [
        "tests/v5/test_a.py",
        "tests/v5/test_b.py",
    ]


def test_detects_lockfile_and_venv_and_pin_drifts(tmp_path: Path):
    mod = _load_module()
    repo = _make_clean_repo(tmp_path)

    # 1. Node pin drift vs CI
    (repo / ".node-version").write_text("22\n", encoding="utf-8")
    # 2. pnpm manifest drift vs pnpm-lock.yaml
    (repo / "packages" / "core" / "package.json").write_text(
        json.dumps({"name": "core", "dependencies": {"zod": "^4.0.0"}}),
        encoding="utf-8",
    )
    # 3. venv Python minor drift (the exact 3.14 vs 3.12 trap)
    (repo / "python" / ".venv" / "pyvenv.cfg").write_text(
        "version_info = 3.14.9\n", encoding="utf-8"
    )
    # 4. unlocked uv run in harness.py
    (repo / "scripts" / "harness.py").write_text(
        'cmd = "uv run pytest"\n', encoding="utf-8"
    )

    report = mod.run_diagnostics(repo, runner=_fake_runner_ok)
    by_id = {c["id"]: c for c in report["checks"]}
    assert report["summary"]["ok"] is False
    assert by_id["node.version"]["status"] == "FAIL"
    assert by_id["pnpm.lockfile"]["status"] == "FAIL"
    assert by_id["workspace.python_venv"]["status"] == "FAIL"
    assert by_id["scripts.locked_parity"]["status"] == "FAIL"


def test_fresh_worktree_missing_artifacts_warn_not_crash(tmp_path: Path):
    mod = _load_module()
    repo = _make_clean_repo(tmp_path)
    (repo / "node_modules").rmdir()
    (repo / "packages" / "core" / "dist" / "index.js").unlink()
    (repo / "python" / ".venv" / "pyvenv.cfg").unlink()

    report = mod.run_diagnostics(repo, runner=_fake_runner_ok)
    by_id = {c["id"]: c for c in report["checks"]}
    assert report["summary"]["fail"] == 0
    assert by_id["workspace.node_modules"]["status"] == "WARN"
    assert by_id["workspace.dist"]["status"] == "WARN"
    assert by_id["workspace.python_venv"]["status"] == "WARN"


def test_real_repo_cli_json_smoke():
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--json"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert len(proc.stdout.encode("utf-8")) < 16384
    data = json.loads(proc.stdout)
    assert "summary" in data and "checks" in data
    by_id = {c["id"]: c for c in data["checks"]}
    assert by_id["node.version"]["status"] == "PASS"
    assert by_id["pnpm.lockfile"]["status"] == "PASS"
    assert by_id["uv.lockfile"]["status"] == "PASS"
    assert by_id["scripts.locked_parity"]["status"] == "PASS"
