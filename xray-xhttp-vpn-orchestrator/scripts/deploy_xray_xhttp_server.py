#!/usr/bin/env python3
"""Dry-run or apply a generated Xray/XHTTP build package to an authorized VPS."""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from xhttp_facts import load_json, write_json


def now_tag() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def quote_cmd(args: list[str]) -> str:
    return " ".join(shlex.quote(str(arg)) for arg in args)


def ssh_base(args: argparse.Namespace) -> list[str]:
    command = ["ssh", "-p", str(args.port), "-o", "BatchMode=yes"]
    if args.identity_file:
        command.extend(["-i", str(args.identity_file)])
    command.append(f"{args.user}@{args.host}")
    return command


def scp_base(args: argparse.Namespace) -> list[str]:
    command = ["scp", "-P", str(args.port), "-o", "BatchMode=yes"]
    if args.identity_file:
        command.extend(["-i", str(args.identity_file)])
    return command


def run_command(command: list[str], *, dry_run: bool) -> dict[str, Any]:
    if dry_run:
        return {"command": quote_cmd(command), "status": "planned", "returncode": None, "stdout": "", "stderr": ""}
    proc = subprocess.run(command, text=True, capture_output=True, timeout=120)
    return {
        "command": quote_cmd(command),
        "status": "passed" if proc.returncode == 0 else "failed",
        "returncode": proc.returncode,
        "stdout": proc.stdout[-4000:],
        "stderr": proc.stderr[-4000:],
    }


def remote(args: argparse.Namespace, script: str) -> list[str]:
    return [*ssh_base(args), "sudo", "sh", "-lc", script]


def validate_package(package_dir: Path) -> list[str]:
    errors = []
    decision_path = package_dir / "build-decision.json"
    config_path = package_dir / "server" / "config.json"
    nginx_path = package_dir / "server" / "nginx-xhttp-location.conf"
    for path in (decision_path, config_path, nginx_path):
        if not path.exists():
            errors.append(f"missing {path.relative_to(package_dir)}")
    if decision_path.exists():
        decision = load_json(decision_path)
        if decision.get("status") != "working_artifact":
            errors.append(f"build package status is {decision.get('status')!r}, expected working_artifact")
    return errors


def deploy(args: argparse.Namespace) -> dict[str, Any]:
    package_dir = args.package_dir.resolve()
    errors = validate_package(package_dir)
    if args.apply and not args.acknowledge_live_mutation:
        errors.append("--apply requires --acknowledge-live-mutation")
    if args.apply and not args.host:
        errors.append("--apply requires --host")
    if args.reload_services and not args.apply:
        errors.append("--reload-services is meaningful only with --apply")
    if not args.host:
        errors.append("--host missing")

    report: dict[str, Any] = {
        "report_version": "xray-xhttp-server-deploy.2026-07-09.v1",
        "mode": "apply" if args.apply else "dry_run",
        "status": "blocked_invalid_input" if errors else ("planned" if not args.apply else "in_progress"),
        "package_dir": str(package_dir),
        "target": {"host": args.host, "user": args.user, "port": args.port},
        "remote_paths": {
            "xray_config": args.remote_xray_config,
            "nginx_location": args.nginx_location_path,
        },
        "backup_dir": None,
        "errors": errors,
        "steps": [],
    }
    if errors:
        return report

    tag = now_tag()
    remote_tmp = f"{args.remote_workdir.rstrip('/')}/xray-xhttp-{tag}"
    backup_dir = f"{args.remote_backup_root.rstrip('/')}/preflight-xray-xhttp-{tag}"
    report["backup_dir"] = backup_dir
    dry_run = not args.apply

    config_src = package_dir / "server" / "config.json"
    nginx_src = package_dir / "server" / "nginx-xhttp-location.conf"
    config_tmp = f"{remote_tmp}/config.json"
    nginx_tmp = f"{remote_tmp}/nginx-xhttp-location.conf"

    planned_steps = [
        remote(args, f"mkdir -p {shlex.quote(remote_tmp)} {shlex.quote(backup_dir)}"),
        [*scp_base(args), str(config_src), f"{args.user}@{args.host}:{config_tmp}"],
        [*scp_base(args), str(nginx_src), f"{args.user}@{args.host}:{nginx_tmp}"],
        remote(args, f"test -f {shlex.quote(args.remote_xray_config)} && cp -a {shlex.quote(args.remote_xray_config)} {shlex.quote(backup_dir)}/config.json || true"),
        remote(args, f"xray run -test -config {shlex.quote(config_tmp)}"),
        remote(args, f"install -m 600 {shlex.quote(config_tmp)} {shlex.quote(args.remote_xray_config)}"),
    ]
    if args.nginx_location_path:
        planned_steps.extend([
            remote(args, f"test -f {shlex.quote(args.nginx_location_path)} && cp -a {shlex.quote(args.nginx_location_path)} {shlex.quote(backup_dir)}/nginx-xhttp-location.conf || true"),
            remote(args, f"install -m 644 {shlex.quote(nginx_tmp)} {shlex.quote(args.nginx_location_path)}"),
            remote(args, "nginx -t"),
        ])
    if args.reload_services:
        planned_steps.append(remote(args, "systemctl reload nginx && systemctl restart xray"))
        planned_steps.append(remote(args, "systemctl is-active nginx && systemctl is-active xray"))

    for command in planned_steps:
        step = run_command(command, dry_run=dry_run)
        report["steps"].append(step)
        if step["status"] == "failed":
            report["status"] = "failed"
            report["errors"].append(f"command failed: {step['command']}")
            return report

    report["status"] = "planned" if dry_run else "applied"
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Deploy an Xray/XHTTP server build package over SSH")
    parser.add_argument("--package-dir", required=True, type=Path)
    parser.add_argument("--host", required=True)
    parser.add_argument("--user", default="root")
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--identity-file", type=Path)
    parser.add_argument("--remote-xray-config", default="/usr/local/etc/xray/config.json")
    parser.add_argument("--nginx-location-path", help="Remote nginx include/location file to replace; omit to deploy Xray config only.")
    parser.add_argument("--remote-workdir", default="/tmp")
    parser.add_argument("--remote-backup-root", default="/root")
    parser.add_argument("--reload-services", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--acknowledge-live-mutation", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    report = deploy(args)
    output = args.output or (args.package_dir / "deploy-report.json")
    write_json(output, report)
    print(json.dumps({"status": report["status"], "report": str(output)}, indent=2, sort_keys=True))
    return 0 if report["status"] in ("planned", "applied") else 1


if __name__ == "__main__":
    raise SystemExit(main())
