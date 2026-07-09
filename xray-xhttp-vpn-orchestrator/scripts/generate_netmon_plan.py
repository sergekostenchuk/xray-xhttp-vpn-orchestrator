#!/usr/bin/env python3
"""Generate an observability plan for FI/DE Xray XHTTP endpoints."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from xhttp_facts import load_json, write_json


def endpoint_checks(endpoint: dict[str, Any]) -> list[dict[str, str]]:
    endpoint_id = endpoint["endpoint_id"]
    fqdn = endpoint["fqdn"]
    path = endpoint["xhttp"]["path"]
    checks = [
        {"id": f"{endpoint_id}.https", "command": f"curl -I --http2 https://{fqdn}/", "expect": "HTTP 200/301/302 from fallback site"},
        {"id": f"{endpoint_id}.xhttp_plain_probe", "command": f"curl -I --http2 https://{fqdn}{path}", "expect": "non-site response; not fallback page"},
        {"id": f"{endpoint_id}.xray_stats", "command": "xray api statsquery --server 127.0.0.1:10085", "expect": "per-user counters after client smoke"},
        {"id": f"{endpoint_id}.nginx_config", "command": "nginx -t", "expect": "successful"},
        {"id": f"{endpoint_id}.xray_config", "command": "xray run -test -c /usr/local/etc/xray/config.json", "expect": "Configuration OK"},
    ]
    return checks


def generate(packet: dict[str, Any]) -> dict[str, Any]:
    endpoints = packet.get("endpoints") or []
    checks = []
    for endpoint in endpoints:
        checks.extend(endpoint_checks(endpoint))
    return {
        "report_version": "xray-xhttp-netmon-plan.2026-07-09.v1",
        "status": "passed" if checks else "blocked_missing_facts",
        "endpoint_count": len(endpoints),
        "checks": checks,
        "do_not_store": ["raw UUIDs", "client links", "private keys", "bearer tokens", "unredacted subscription URIs"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate XHTTP observability plan")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = generate(load_json(args.input))
    output = args.output or args.input.with_suffix(".netmon-plan.json")
    write_json(output, report)
    print(f"{report['status']}: {output}")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
