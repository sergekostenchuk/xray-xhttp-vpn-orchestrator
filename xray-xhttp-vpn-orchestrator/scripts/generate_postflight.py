#!/usr/bin/env python3
"""Generate a VPN/DPI postflight checklist from a build manifest or facts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


CHECKS = [
    ("public_ipv4", "Check public IPv4 after tunnel/import."),
    ("public_ipv6", "Check IPv6 path or confirm IPv6 is disabled/routed deliberately."),
    ("dns_path", "Check DNS resolver path and DNS leak behavior."),
    ("blocked_route", "Check a blocked/global destination uses the expected tunnel/proxy."),
    ("ru_direct_route", "If split tunnel is enabled, check Russian/direct services stay direct."),
    ("kill_switch", "Check fail-open/fail-closed behavior when the tunnel is stopped."),
    ("udp_reachability", "Check UDP only when the selected branch requires UDP."),
    ("mtu_mss", "Check MTU/MSS symptoms if pages load but media/images hang."),
    ("latency_packet_loss", "Record latency and packet loss before tuning."),
    ("client_logs", "Capture client logs without secrets when import/connect fails.")
]


def generate(packet: dict, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = ["# VPN/DPI Postflight Checklist", ""]
    report = {"report_version": "vpn-dpi-postflight.2026-07-07.v1", "checks": []}
    for check_id, text in CHECKS:
        status = "manual_check_needed"
        lines.append(f"- [ ] `{check_id}`: {text}")
        report["checks"].append({"id": check_id, "description": text, "status": status})
    lines.extend([
        "",
        "Do not paste private keys, raw live configs, bearer tokens, or public subscription URIs into reports.",
        "Mark any check as executed only when command output or user-provided observation exists.",
    ])
    (out_dir / "checklist.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_dir / "postflight-report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate VPN/DPI postflight checklist")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    packet = json.loads(args.input.read_text(encoding="utf-8"))
    report = generate(packet, args.out)
    print(json.dumps({"status": "ok", "checks": len(report["checks"]), "out": str(args.out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
