"""Regression and stress tests for scripts/nordvpn/verify_nordvpn_remote.py."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "scripts" / "nordvpn" / "verify_nordvpn_remote.py"
sys.path.insert(0, str(SCRIPT_PATH.parent))

import verify_nordvpn_remote as mod  # noqa: E402


def _make_settings_db(path: Path, rows: list[tuple[str, str]]) -> Path:
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE Settings (Key TEXT PRIMARY KEY, Value TEXT)")
    conn.executemany("INSERT INTO Settings (Key, Value) VALUES (?, ?)", rows)
    conn.commit()
    conn.close()
    return path


class TestUtf8ByteLimit:
    @pytest.mark.parametrize("max_bytes", [0, 1, 2, 3, 5, 16, 31, 32, 64, 128])
    def test_multibyte_japanese_and_emoji_never_exceed_cap(self, max_bytes: int) -> None:
        sample = "日本語テスト🚀NordVPN切断調査レポート" * 20
        out = mod.truncate_utf8_bytes(sample, max_bytes)
        encoded = out.encode("utf-8")
        assert len(encoded) <= max_bytes
        # Round-trip proves no broken UTF-8 surrogate or split sequence
        assert encoded.decode("utf-8") == out

    def test_exact_boundary_not_truncated(self) -> None:
        sample = "abcあいう"
        exact = len(sample.encode("utf-8"))
        assert mod.truncate_utf8_bytes(sample, exact) == sample


class TestSecretRedaction:
    def test_redacts_csrf_token_and_private_ip_but_keeps_public_dns(self) -> None:
        raw = (
            "--csrf_token 012a2b99-be27-488b-97b7-4dace715e926 "
            "Bearer eyJhbGciOiJIUzI1NiJ9.secret "
            "peer=100.108.186.134 dns=1.1.1.1"
        )
        redacted = mod.redact_sensitive(raw)
        assert "012a2b99-be27-488b-97b7-4dace715e926" not in redacted
        assert "eyJhbGciOiJIUzI1NiJ9" not in redacted
        assert "100.108.186.134" not in redacted
        assert "1.1.1.1" in redacted
        assert "<REDACTED>" in redacted
        assert "<REDACTED_IP>" in redacted


class TestSplitTunnelingEvaluation:
    def test_option_a_whitelist_pass(self, tmp_path: Path) -> None:
        db = _make_settings_db(
            tmp_path / "settings.db",
            [
                ("SplitTunneling:IsEnabled", "True"),
                ("SplitTunneling:Mode", "VpnEnabledForApps"),
                ("SplitTunneling:Apps:0:Name", "SomeVpnOnlyApp"),
                ("SplitTunneling:Apps:0:Path", r"C:\Apps\VpnOnly\app.exe"),
            ],
        )
        settings = mod.read_nordvpn_settings(db)
        targets = [
            {"role": "chrome", "path": r"C:\Program Files\Google\Chrome\Application\chrome.exe"},
            {"role": "claude_code_embedded", "path": r"C:\Users\user\AppData\Local\Claude-Data\claude_x\claude-code\2.1.358\30b9c0b19dc4\claude.exe"},
        ]
        ev = mod.evaluate_state(settings, targets)
        assert ev["status"] == "PASS"
        assert ev["issues"] == []

    def test_option_a_whitelist_fails_if_chrome_inside_vpn_list(self, tmp_path: Path) -> None:
        chrome = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        db = _make_settings_db(
            tmp_path / "settings.db",
            [
                ("SplitTunneling:IsEnabled", "True"),
                ("SplitTunneling:Mode", "VpnEnabledForApps"),
                ("SplitTunneling:Apps:0:Path", chrome),
            ],
        )
        settings = mod.read_nordvpn_settings(db)
        ev = mod.evaluate_state(settings, [{"role": "chrome", "path": chrome}])
        assert ev["status"] == "FAIL"
        assert any("inside VPN list" in i for i in ev["issues"])

    def test_option_b_blacklist_detects_version_drift_2_1_355_to_358(self, tmp_path: Path) -> None:
        old_cc = r"C:\Users\user\AppData\Local\Claude-Data\claude_x\claude-code\2.1.355\3a052a0fad0a\claude.exe"
        new_cc = r"C:\Users\user\AppData\Local\Claude-Data\claude_x\claude-code\2.1.358\30b9c0b19dc4\claude.exe"
        db = _make_settings_db(
            tmp_path / "settings.db",
            [
                ("SplitTunneling:IsEnabled", "True"),
                ("SplitTunneling:Mode", "VpnDisabledForApps"),
                ("SplitTunneling:Apps:0:Path", old_cc),
            ],
        )
        settings = mod.read_nordvpn_settings(db)
        targets = [
            {"role": "claude_code_embedded", "path": old_cc},
            {"role": "claude_code_embedded", "path": new_cc},
        ]
        ev = mod.evaluate_state(settings, targets)
        assert ev["status"] == "FAIL"
        assert any("1/2" in i for i in ev["issues"])
        assert any("Multiple claude-code versions" in w for w in ev["warnings"])

    def test_missing_db_returns_fail_without_crash(self, tmp_path: Path) -> None:
        settings = mod.read_nordvpn_settings(tmp_path / "nonexistent.db")
        assert settings["available"] is False
        ev = mod.evaluate_state(settings, [])
        assert ev["status"] == "FAIL"


class TestCliByteCap:
    def test_cli_enforces_max_bytes_for_text_and_json(self, tmp_path: Path) -> None:
        db = _make_settings_db(
            tmp_path / "settings.db",
            [
                ("SplitTunneling:IsEnabled", "True"),
                ("SplitTunneling:Mode", "VpnDisabledForApps"),
                ("SplitTunneling:Apps:0:Name", "language_server"),
                ("SplitTunneling:Apps:0:Path", r"C:\bin\language_server.exe"),
                ("SplitTunneling:Apps:0:StartupArgs", "--csrf_token 99999999-aaaa-bbbb-cccc-111111111111"),
            ],
        )
        for extra_args, cap in [(["--max-bytes", "256"], 256), (["--json", "--max-bytes", "160"], 160)]:
            proc = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--db", str(db), "--skip-network", *extra_args],
                capture_output=True,
                timeout=10,
            )
            assert len(proc.stdout) <= cap
            decoded = proc.stdout.decode("utf-8")
            assert "99999999-aaaa-bbbb-cccc-111111111111" not in decoded
            if "--json" in extra_args:
                parsed = json.loads(decoded)
                assert "status" in parsed
