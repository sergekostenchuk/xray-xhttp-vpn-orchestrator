#!/usr/bin/env python3
"""Validate generated Xray server configs without assuming xray is installed."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path


PLACEHOLDERS = ["YOUR_DOMAIN", "UUID_HERE", "SERVER_IP", "PRIVATE_KEY_HERE", "CHANGE_ME", "TODO"]


def validate_config(config_path: Path, expected_path: Path | None = None) -> dict:
    report = {
        "report_version": "vpn-dpi-xray-server-validation.2026-07-07.v1",
        "config": str(config_path),
        "status": "passed",
        "parser_status": "not_run",
        "tool_status": "not_run",
        "checks": [],
        "errors": [],
        "tool_output": None,
    }
    text = config_path.read_text(encoding="utf-8")
    hits = [token for token in PLACEHOLDERS if token in text]
    if hits:
        report["errors"].append({"placeholder_tokens": hits})
    try:
        data = json.loads(text)
        report["parser_status"] = "passed"
    except json.JSONDecodeError as exc:
        report["parser_status"] = "failed"
        report["errors"].append(f"json parse failed: {exc}")
        report["status"] = "failed"
        return report

    if not isinstance(data.get("inbounds"), list) or not data["inbounds"]:
        report["errors"].append("missing non-empty inbounds")
    if not isinstance(data.get("outbounds"), list) or not data["outbounds"]:
        report["errors"].append("missing non-empty outbounds")
    inbound = data.get("inbounds", [{}])[0]
    if inbound.get("protocol") != "vless":
        report["errors"].append("first inbound protocol is not vless")
    stream = inbound.get("streamSettings") or {}
    if stream.get("network") == "xhttp":
        xhttp = stream.get("xhttpSettings") or {}
        for key in ("path", "host", "mode"):
            if not xhttp.get(key):
                report["errors"].append(f"missing xhttpSettings.{key}")
    if stream.get("security") == "tls":
        tls = stream.get("tlsSettings") or {}
        certs = tls.get("certificates") or []
        if not certs:
            report["errors"].append("missing tlsSettings.certificates")

    if expected_path:
        expected = json.loads(expected_path.read_text(encoding="utf-8"))
        for key, expected_value in expected.items():
            if key == "port" and inbound.get("port") != expected_value:
                report["errors"].append(f"port mismatch: expected {expected_value}, got {inbound.get('port')}")
            if key == "uuid":
                users = ((inbound.get("settings") or {}).get("clients") or [])
                if expected_value not in [u.get("id") for u in users]:
                    report["errors"].append("expected uuid not found")

    xray = shutil.which("xray")
    if xray:
        proc = subprocess.run([xray, "run", "-test", "-config", str(config_path)], text=True, capture_output=True, timeout=30)
        report["tool_status"] = "passed" if proc.returncode == 0 else "failed"
        report["tool_output"] = {
            "command": [xray, "run", "-test", "-config", str(config_path)],
            "returncode": proc.returncode,
            "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-4000:],
        }
        if proc.returncode != 0:
            report["errors"].append("xray tool test failed")
    else:
        report["tool_status"] = "tool_unavailable"

    if report["errors"]:
        report["status"] = "failed"
    elif report["tool_status"] == "tool_unavailable":
        report["status"] = "passed_static"
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Xray server config")
    parser.add_argument("config", type=Path)
    parser.add_argument("--expected", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    report = validate_config(args.config, args.expected)
    out = args.output or (args.config.parent / "server-validation-report.json")
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "report": str(out), "tool_status": report["tool_status"]}, indent=2))
    return 0 if report["status"] in ("passed", "passed_static") else 1


if __name__ == "__main__":
    raise SystemExit(main())
