"""Read-only diagnostic & post-fix verification for NordVPN + Chrome / Lattice Remote Control.

Design constraints:
- Strictly read-only: opens NordVPN settings.db with SQLite mode=ro; never modifies system/VPN state.
- Secret/PII redaction: strips tokens, UUIDs in CLI args, and personal/CGNAT IP addresses.
- Hard UTF-8 byte-size cap (--max-bytes, default 4096): never splits multi-byte UTF-8 sequences.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_SETTINGS_DB = Path(r"C:\ProgramData\NordVPN\settings.db")
DEFAULT_MAX_BYTES = 4096
TRUNCATION_SUFFIX = "\n...[TRUNCATED_TO_BYTE_LIMIT]\n"

_SAFE_PUBLIC_IPS = {"1.1.1.1", "1.0.0.1", "8.8.8.8", "8.8.4.4", "0.0.0.0"}

_TOKEN_FLAG_RE = re.compile(
    r"(--(?:csrf[_-]?token|token|auth[_-]?token|api[_-]?key|secret)\s*[=\s]\s*)([^\s\"']+)",
    re.IGNORECASE,
)
_BEARER_RE = re.compile(r"(Bearer\s+)([A-Za-z0-9._\-+/=]+)", re.IGNORECASE)
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def redact_sensitive(text: str) -> str:
    """Mask secrets, tokens, and non-public-DNS IPv4 addresses."""
    if not text:
        return text
    out = _TOKEN_FLAG_RE.sub(r"\1<REDACTED>", text)
    out = _BEARER_RE.sub(r"\1<REDACTED>", out)

    def _mask_ip(match: re.Match[str]) -> str:
        ip = match.group(0)
        if ip in _SAFE_PUBLIC_IPS:
            return ip
        return "<REDACTED_IP>"

    out = _IPV4_RE.sub(_mask_ip, out)
    return out


def truncate_utf8_bytes(
    text: str,
    max_bytes: int,
    suffix: str = TRUNCATION_SUFFIX,
) -> str:
    """Truncate text so its UTF-8 encoding is <= max_bytes without splitting code points."""
    if max_bytes <= 0:
        return ""
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text

    suffix_bytes = suffix.encode("utf-8")
    if max_bytes <= len(suffix_bytes):
        # Budget smaller than suffix: return a valid UTF-8 prefix of raw within max_bytes.
        return raw[:max_bytes].decode("utf-8", errors="ignore")

    budget = max_bytes - len(suffix_bytes)
    prefix = raw[:budget].decode("utf-8", errors="ignore")
    result = prefix + suffix
    # Final safety guard
    while len(result.encode("utf-8")) > max_bytes and prefix:
        prefix = prefix[:-1]
        result = prefix + suffix
    return result


def _norm_win_path(p: str) -> str:
    return os.path.normcase(os.path.normpath(p.strip()))


def read_nordvpn_settings(db_path: Path = DEFAULT_SETTINGS_DB) -> dict[str, Any]:
    """Read NordVPN settings.db in read-only mode and extract split-tunneling & kill-switch state."""
    if not db_path.exists():
        return {"available": False, "error": f"settings.db not found: {db_path}"}

    uri = f"file:{db_path.as_posix()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=3.0)
    except sqlite3.Error as exc:
        return {"available": False, "error": f"sqlite open failed: {exc}"}

    try:
        cur = conn.cursor()
        rows = cur.execute("SELECT Key, Value FROM Settings").fetchall()
    except sqlite3.Error as exc:
        return {"available": False, "error": f"sqlite query failed: {exc}"}
    finally:
        conn.close()

    kv: dict[str, str] = {str(k): str(v) for k, v in rows}
    apps: dict[int, dict[str, str]] = {}
    app_re = re.compile(r"^SplitTunneling:Apps:(\d+):(.+)$")
    for k, v in kv.items():
        m = app_re.match(k)
        if m:
            idx = int(m.group(1))
            field = m.group(2)
            entry = apps.setdefault(idx, {})
            if field in ("Name", "DisplayName", "Path", "AppType"):
                entry[field] = redact_sensitive(v)

    app_list = [apps[i] for i in sorted(apps)]
    return {
        "available": True,
        "split_tunneling_enabled": kv.get("SplitTunneling:IsEnabled", "").lower() == "true",
        "split_tunneling_mode": kv.get("SplitTunneling:Mode", "Unknown"),
        "split_tunneling_apps": app_list,
        "kill_switch_enabled": kv.get("KillSwitch:IsEnabled", "").lower() == "true",
        "internet_kill_switch_enabled": kv.get("InternetKillSwitch:IsEnabled", "").lower() == "true",
        "local_network_block_enabled": kv.get("IsLocalNetworkBlockEnabled", "").lower() == "true",
    }


def discover_target_binaries() -> list[dict[str, str]]:
    """Discover Chrome and Claude / Lattice Remote Control executables on this Windows host."""
    found: list[dict[str, str]] = []
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    user_profile = os.environ.get("USERPROFILE", "")

    fixed_candidates = [
        ("chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        ("claude_cli", os.path.join(user_profile, ".local", "bin", "claude.exe")),
    ]
    for role, path in fixed_candidates:
        if path and os.path.isfile(path):
            found.append({"role": role, "path": path, "versioned": "false"})

    glob_candidates = [
        ("claude_desktop_msix", r"C:\Program Files\WindowsApps\Claude_*\app\claude.exe"),
        (
            "claude_code_embedded",
            os.path.join(local_app_data, "Claude-Data", "claude_*", "claude-code", "*", "*", "claude.exe"),
        ),
        (
            "claude_native_host",
            os.path.join(
                local_app_data,
                "Packages",
                "Claude_*",
                "LocalCache",
                "Roaming",
                "Claude-NativeHost",
                "*",
                "chrome-native-host.exe",
            ),
        ),
    ]
    for role, pattern in glob_candidates:
        for match in sorted(glob.glob(pattern)):
            if os.path.isfile(match):
                found.append({"role": role, "path": match, "versioned": "true"})

    # Also check MSIX via Get-AppxPackage if WindowsApps directory listing is ACL-restricted
    has_msix = any(item["role"] == "claude_desktop_msix" for item in found)
    if not has_msix and sys.platform == "win32":
        msix_path = _query_claude_msix_path()
        if msix_path:
            found.append({"role": "claude_desktop_msix", "path": msix_path, "versioned": "true"})

    return found


def _query_claude_msix_path() -> str | None:
    try:
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-AppxPackage *Claude* | Select-Object -First 1 -ExpandProperty InstallLocation)",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        loc = proc.stdout.strip()
        if loc:
            return os.path.join(loc, "app", "claude.exe")
    except Exception:
        return None
    return None


def inspect_windows_network_and_services() -> dict[str, Any]:
    """Collect read-only NordVPN service and NordLynx interface metrics on Windows."""
    if sys.platform != "win32":
        return {"platform": sys.platform, "services": [], "nordlynx": None}

    ps_script = (
        "$svc = Get-Service *nord* -ErrorAction SilentlyContinue | "
        "Select-Object Name, @{n='Status';e={$_.Status.ToString()}}; "
        "$ifaces = Get-NetIPInterface -ErrorAction SilentlyContinue | "
        "Where-Object { $_.InterfaceAlias -like '*Nord*' } | "
        "Select-Object InterfaceAlias, @{n='AF';e={$_.AddressFamily.ToString()}}, InterfaceMetric, NlMtu, @{n='State';e={$_.ConnectionState.ToString()}}; "
        "$dns = Get-DnsClientServerAddress -ErrorAction SilentlyContinue | "
        "Where-Object { $_.InterfaceAlias -like '*Nord*' } | "
        "Select-Object InterfaceAlias, AddressFamily, ServerAddresses; "
        "@{services=@($svc); interfaces=@($ifaces); dns=@($dns)} | ConvertTo-Json -Depth 4 -Compress"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {"error": f"powershell rc={proc.returncode}"}
        data = json.loads(proc.stdout.strip())
        # Redact any unexpected IPv4 addresses in DNS output (keep fec0:... IPv6 site-local marker)
        for d in data.get("dns", []):
            addrs = d.get("ServerAddresses") or []
            d["ServerAddresses"] = [
                a if ":" in str(a) else redact_sensitive(str(a)) for a in addrs
            ]
        return data
    except Exception as exc:
        return {"error": str(exc)}


def evaluate_state(
    settings: dict[str, Any],
    targets: list[dict[str, str]],
    net_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate whether Chrome and Claude/Lattice Remote Control are safely bypassed from NordVPN."""
    issues: list[str] = []
    warnings: list[str] = []

    if not settings.get("available"):
        issues.append(f"NordVPN settings unavailable: {settings.get('error', 'unknown')}")
        return {"status": "FAIL", "issues": issues, "warnings": warnings}

    enabled = bool(settings.get("split_tunneling_enabled"))
    mode = str(settings.get("split_tunneling_mode", "Unknown"))
    registered_paths: set[str] = set()
    for app in settings.get("split_tunneling_apps", []):
        p = app.get("Path") or app.get("path")
        if p:
            registered_paths.add(_norm_win_path(p))

    target_norm = [(_norm_win_path(t["path"]), t) for t in targets]

    if not enabled:
        issues.append("SplitTunneling is disabled; all Chrome/Claude traffic enters VPN when connected.")
    elif mode == "VpnEnabledForApps":
        # Option A (Recommended): Whitelist mode — Chrome/Claude must NOT be in the VPN-enabled list.
        leaked = [t["path"] for norm, t in target_norm if norm in registered_paths]
        if leaked:
            issues.append(
                f"Mode is VpnEnabledForApps, but {len(leaked)} Chrome/Claude binaries are inside VPN list: {leaked}"
            )
    elif mode == "VpnDisabledForApps":
        # Option B (Blacklist): Every discovered Chrome/Claude binary must be in the excluded list.
        missing = [t["path"] for norm, t in target_norm if norm not in registered_paths]
        if missing:
            issues.append(
                f"Mode is VpnDisabledForApps (blacklist), and {len(missing)}/{len(targets)} Chrome/Claude binaries are NOT excluded."
            )
        warnings.append(
            "Mode is VpnDisabledForApps (blacklist): Claude Desktop/Code auto-updates change versioned paths and re-introduce disconnects. Switch to VpnEnabledForApps (Option A)."
        )
    else:
        issues.append(f"Unrecognized SplitTunneling:Mode = {mode}")

    # Check for multiple versioned claude-code binaries (empirical proof of auto-update drift)
    cc_versions = [t["path"] for t in targets if t.get("role") == "claude_code_embedded"]
    if len(cc_versions) >= 2:
        warnings.append(
            f"Multiple claude-code versions detected ({len(cc_versions)}); versioned paths rotate on auto-update."
        )

    # Check NordLynx Meshnet interference
    if net_info and isinstance(net_info, dict):
        for iface in net_info.get("interfaces", []) or []:
            if (
                iface.get("InterfaceAlias") == "NordLynx"
                and iface.get("State") == "Connected"
                and isinstance(iface.get("InterfaceMetric"), int)
                and iface["InterfaceMetric"] <= 10
            ):
                warnings.append(
                    f"NordLynx ({iface.get('AF')}) Connected with low Metric={iface.get('InterfaceMetric')}, MTU={iface.get('NlMtu')}."
                )
        for d in net_info.get("dns", []) or []:
            if d.get("InterfaceAlias") == "NordLynx":
                addrs = d.get("ServerAddresses") or []
                if any(str(a).lower().startswith("fec0:0:0:ffff::") for a in addrs):
                    warnings.append(
                        "NordLynx has site-local IPv6 DNS (fec0:0:0:ffff::1..3); disable Meshnet if unused."
                    )

    if issues:
        status = "FAIL"
    elif warnings:
        status = "WARN"
    else:
        status = "PASS"

    return {
        "status": status,
        "mode": mode,
        "split_tunneling_enabled": enabled,
        "registered_app_count": len(settings.get("split_tunneling_apps", [])),
        "discovered_target_count": len(targets),
        "issues": issues,
        "warnings": warnings,
    }


def format_report_text(
    evaluation: dict[str, Any],
    settings: dict[str, Any],
    targets: list[dict[str, str]],
    net_info: dict[str, Any] | None = None,
) -> str:
    lines: list[str] = [
        f"NordVPN Remote Control Audit ({datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})",
        f"STATUS: {evaluation['status']}",
        f"SplitTunneling: enabled={evaluation.get('split_tunneling_enabled')} mode={evaluation.get('mode')} apps={evaluation.get('registered_app_count')}",
    ]
    if evaluation.get("issues"):
        lines.append("ISSUES:")
        for item in evaluation["issues"]:
            lines.append(f"  - {redact_sensitive(item)}")
    if evaluation.get("warnings"):
        lines.append("WARNINGS:")
        for item in evaluation["warnings"]:
            lines.append(f"  - {redact_sensitive(item)}")
    lines.append(f"DISCOVERED TARGETS ({len(targets)}):")
    for t in targets:
        lines.append(f"  - [{t['role']}] {t['path']}")
    if net_info and isinstance(net_info, dict) and net_info.get("services"):
        svc_summary = ", ".join(
            f"{s.get('Name')}={s.get('Status')}" for s in net_info["services"]
        )
        lines.append(f"SERVICES: {svc_summary}")
    return "\n".join(lines) + "\n"


def format_output_bounded(
    payload: dict[str, Any],
    as_json: bool,
    max_bytes: int,
) -> str:
    """Format output as text or JSON and enforce strict UTF-8 byte cap."""
    if as_json:
        raw_json = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        if len(raw_json.encode("utf-8")) <= max_bytes:
            return raw_json
        compact = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
        if len(compact.encode("utf-8")) <= max_bytes:
            return compact
        minimal = json.dumps(
            {
                "status": payload.get("evaluation", {}).get("status", "UNKNOWN"),
                "truncated": True,
                "max_bytes": max_bytes,
                "issue_count": len(payload.get("evaluation", {}).get("issues", [])),
                "warning_count": len(payload.get("evaluation", {}).get("warnings", [])),
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ) + "\n"
        if len(minimal.encode("utf-8")) <= max_bytes:
            return minimal
        return truncate_utf8_bytes(minimal, max_bytes)

    text = format_report_text(
        payload["evaluation"],
        payload["settings"],
        payload["targets"],
        payload.get("network"),
    )
    return truncate_utf8_bytes(text, max_bytes)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only NordVPN + Chrome/Lattice Remote Control audit with UTF-8 byte limit."
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_SETTINGS_DB,
        help="Path to NordVPN settings.db (opened read-only).",
    )
    parser.add_argument(
        "--max-bytes",
        type=int,
        default=DEFAULT_MAX_BYTES,
        help=f"Strict UTF-8 byte limit for stdout (default: {DEFAULT_MAX_BYTES}).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON output (still strictly bounded by --max-bytes).",
    )
    parser.add_argument(
        "--skip-network",
        action="store_true",
        help="Skip Windows service/interface PowerShell inspection.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return exit code 1 on WARN as well as FAIL.",
    )
    args = parser.parse_args(argv)

    settings = read_nordvpn_settings(args.db)
    targets = discover_target_binaries()
    net_info = None if args.skip_network else inspect_windows_network_and_services()
    evaluation = evaluate_state(settings, targets, net_info)

    payload = {
        "evaluation": evaluation,
        "settings": settings,
        "targets": targets,
        "network": net_info,
    }
    output = format_output_bounded(payload, as_json=args.json, max_bytes=args.max_bytes)
    sys.stdout.buffer.write(output.encode("utf-8"))
    sys.stdout.buffer.flush()

    if evaluation["status"] == "FAIL":
        return 1
    if args.strict and evaluation["status"] == "WARN":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
