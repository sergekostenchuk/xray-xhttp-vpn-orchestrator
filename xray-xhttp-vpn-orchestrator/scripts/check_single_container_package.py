#!/usr/bin/env python3
"""Check that the XHTTP group installs as one visible skill container."""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

from xhttp_facts import write_json


EXPECTED_WORKERS = {
    "dns-api-provisioner",
    "dns-delegation-advisor",
    "dns-endpoint-selector",
    "observability-netmon-planner",
    "runtime-diagnostics",
    "split-routing-auditor",
    "xray-client-json-factory",
    "xray-endpoint-provisioner",
    "xray-xhttp-context-auditor",
    "xray-xhttp-server-builder",
}


def list_paths(path: Path) -> list[str]:
    if path.is_dir():
        return [str(item.relative_to(path)) for item in path.rglob("*") if item.is_file()]
    with zipfile.ZipFile(path) as archive:
        prefix = ""
        names = archive.namelist()
        if names and names[0].split("/", 1)[0] == "xray-xhttp-vpn-orchestrator":
            prefix = "xray-xhttp-vpn-orchestrator/"
        return [name.removeprefix(prefix) for name in names if not name.endswith("/")]


def check(path: Path) -> dict:
    paths = list_paths(path)
    skill_files = [p for p in paths if p.endswith("SKILL.md")]
    worker_files = [p for p in paths if p.endswith("WORKER.md")]
    workers = {Path(p).parts[-2] for p in worker_files if len(Path(p).parts) >= 2}
    errors = []
    if skill_files != ["SKILL.md"]:
        errors.append(f"expected exactly one top-level SKILL.md, got {skill_files}")
    nested_skill_files = [p for p in skill_files if p != "SKILL.md"]
    if nested_skill_files:
        errors.append(f"nested runtime-triggerable SKILL.md files found: {nested_skill_files}")
    if workers != EXPECTED_WORKERS:
        errors.append(f"worker set mismatch: missing={sorted(EXPECTED_WORKERS - workers)} extra={sorted(workers - EXPECTED_WORKERS)}")
    return {
        "report_version": "xray-xhttp-single-container.2026-07-09.v1",
        "path": str(path),
        "status": "passed" if not errors else "failed",
        "skill_files": skill_files,
        "worker_files": worker_files,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Check single-skill container shape")
    parser.add_argument("path", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = check(args.path)
    if args.output:
        write_json(args.output, report)
    print(f"{report['status']}: {args.path}")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
