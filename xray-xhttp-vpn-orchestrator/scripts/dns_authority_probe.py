#!/usr/bin/env python3
"""Read-only DNS authority probe for Xray/XHTTP endpoint domains."""

from __future__ import annotations

import argparse
import shutil
import socket
import subprocess
from pathlib import Path
from typing import Any

from xhttp_facts import FactError, load_json, reject_placeholders, validate_domain, validate_public_ip, write_json


def run_tool(args: list[str], timeout: int = 20) -> dict[str, Any]:
    tool = shutil.which(args[0])
    if not tool:
        return {"status": "tool_unavailable", "command": args, "stdout": "", "stderr": ""}
    try:
        proc = subprocess.run([tool, *args[1:]], text=True, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        return {
            "status": "timeout",
            "command": [tool, *args[1:]],
            "stdout": (exc.stdout or "").strip() if isinstance(exc.stdout, str) else "",
            "stderr": (exc.stderr or "").strip() if isinstance(exc.stderr, str) else "",
        }
    return {
        "status": "passed" if proc.returncode == 0 else "failed",
        "command": [tool, *args[1:]],
        "returncode": proc.returncode,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
    }


def socket_a_records(fqdn: str) -> list[str]:
    records: set[str] = set()
    for family, _, _, _, sockaddr in socket.getaddrinfo(fqdn, None):
        if family == socket.AF_INET:
            records.add(sockaddr[0])
    return sorted(records)


def probe(packet: dict[str, Any]) -> dict[str, Any]:
    fqdn = packet["fqdn"]
    expected_ipv4 = packet.get("expected_ipv4")
    report: dict[str, Any] = {
        "report_version": "xray-xhttp-dns-authority-probe.2026-07-09.v1",
        "fqdn": fqdn,
        "expected_ipv4": expected_ipv4,
        "status": "passed",
        "errors": [],
        "checks": {},
    }
    try:
        reject_placeholders(packet)
        validate_domain(fqdn, "fqdn")
        if expected_ipv4:
            validate_public_ip(str(expected_ipv4), "expected_ipv4")
    except FactError as exc:
        report["status"] = exc.status
        report["errors"].extend(exc.messages)
        return report

    report["checks"]["dig_a"] = run_tool(["dig", "+short", "A", fqdn])
    report["checks"]["dig_ns"] = run_tool(["dig", "+short", "NS", fqdn])
    report["checks"]["dig_trace"] = run_tool(["dig", "+trace", fqdn], timeout=15)
    report["checks"]["whois"] = run_tool(["whois", fqdn])

    try:
        report["socket_a_records"] = socket_a_records(fqdn)
    except OSError as exc:
        report["errors"].append(f"socket resolution failed: {exc}")
        report["socket_a_records"] = []

    if expected_ipv4 and str(expected_ipv4) not in report["socket_a_records"]:
        report["errors"].append(f"expected IPv4 {expected_ipv4} not found in resolver A records")
    if report["errors"]:
        report["status"] = "failed"
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe DNS authority and A records without API mutation")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = probe(load_json(args.input))
    output = args.output or args.input.with_suffix(".dns-probe.json")
    write_json(output, report)
    print(f"{report['status']}: {output}")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
