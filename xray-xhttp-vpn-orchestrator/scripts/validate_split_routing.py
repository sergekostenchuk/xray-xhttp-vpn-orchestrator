#!/usr/bin/env python3
"""Validate Xray split-routing JSON used by DE/FI XHTTP client profiles."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from xhttp_facts import load_json, write_json


DIRECT_MARKERS = ("geosite:private", "geoip:private", "geoip:ru", "regexp:.*\\.ru$", "domain:.ru")


def outbounds_by_tag(config: dict[str, Any]) -> set[str]:
    return {outbound.get("tag") for outbound in config.get("outbounds") or [] if isinstance(outbound, dict)}


def validate(config: dict[str, Any]) -> dict[str, Any]:
    report = {
        "report_version": "xray-xhttp-split-routing.2026-07-09.v1",
        "status": "passed",
        "errors": [],
        "warnings": [],
        "route_count": 0,
    }
    tags = outbounds_by_tag(config)
    if "direct" not in tags:
        report["errors"].append("missing direct outbound tag")
    if not any(tag and str(tag).startswith("proxy") for tag in tags):
        report["errors"].append("missing proxy outbound tag")

    routing = config.get("routing") or {}
    rules = routing.get("rules") or []
    report["route_count"] = len(rules)
    if not isinstance(rules, list) or not rules:
        report["errors"].append("routing.rules must be non-empty")
        rules = []
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict):
            continue
        outbound_tag = rule.get("outboundTag")
        if outbound_tag and outbound_tag not in tags:
            report["errors"].append(f"routing.rules[{index}].outboundTag references missing outbound tag: {outbound_tag}")

    direct_rules = [rule for rule in rules if isinstance(rule, dict) and rule.get("outboundTag") == "direct"]
    serialized = "\n".join(str(rule) for rule in direct_rules)
    if not any(marker in serialized for marker in DIRECT_MARKERS):
        report["warnings"].append("no recognizable RU/private direct markers found")

    catch_all = [rule for rule in rules if isinstance(rule, dict) and rule.get("outboundTag", "").startswith("proxy") and not rule.get("domain") and not rule.get("ip") and not rule.get("protocol")]
    if not catch_all:
        report["warnings"].append("no explicit proxy catch-all rule found; Xray outbound order must be reviewed")

    if report["errors"]:
        report["status"] = "failed"
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Xray split routing")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = validate(load_json(args.input))
    output = args.output or args.input.with_suffix(".split-routing.json")
    write_json(output, report)
    print(f"{report['status']}: {output}")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
