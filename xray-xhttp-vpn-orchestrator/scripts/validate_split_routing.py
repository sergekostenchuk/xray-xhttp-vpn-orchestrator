#!/usr/bin/env python3
"""Validate Xray split-routing JSON used by DE/FI XHTTP client profiles."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from xhttp_facts import load_json, write_json


EFFECTIVE_FIELD_RULE_KEYS = {
    "domain",
    "ip",
    "port",
    "sourcePort",
    "network",
    "source",
    "user",
    "inboundTag",
    "protocol",
    "attrs",
}

REQUIRED_DIRECT_DOMAIN_MARKERS = {
    "domain:gosuslugi.ru",
    "domain:sberbank.ru",
    "domain:vk.com",
    "domain:yandex.ru",
    "domain:mail.ru",
    "domain:ozon.ru",
    "domain:wildberries.ru",
    "regexp:.*\\.ru$",
    "regexp:.*\\.su$",
    "regexp:.*\\.xn--p1ai$",
}


def effective_field_rule_keys(rule: dict[str, Any]) -> set[str]:
    return {key for key in EFFECTIVE_FIELD_RULE_KEYS if rule.get(key) not in (None, "", [], {})}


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
    outbounds = config.get("outbounds") or []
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
            report["errors"].append(f"routing.rules[{index}] must be an object")
            continue
        if rule.get("type", "field") == "field" and not effective_field_rule_keys(rule):
            report["errors"].append(f"routing.rules[{index}] has no effective match fields")
        outbound_tag = rule.get("outboundTag")
        if outbound_tag and outbound_tag not in tags:
            report["errors"].append(f"routing.rules[{index}].outboundTag references missing outbound tag: {outbound_tag}")

    direct_rules = [rule for rule in rules if isinstance(rule, dict) and rule.get("outboundTag") == "direct"]
    direct_domains = {
        value
        for rule in direct_rules
        for value in (rule.get("domain") or [])
        if isinstance(value, str)
    }
    missing_domain_markers = sorted(REQUIRED_DIRECT_DOMAIN_MARKERS - direct_domains)
    if missing_domain_markers:
        report["errors"].append(f"missing required direct domain markers: {', '.join(missing_domain_markers)}")
    direct_ips = {
        value
        for rule in direct_rules
        for value in (rule.get("ip") or [])
        if isinstance(value, str)
    }
    if "geoip:private" not in direct_ips:
        report["errors"].append("missing geoip:private direct marker")
    if "geoip:ru" not in direct_ips:
        report["errors"].append("missing geoip:ru direct marker")

    first_outbound_tag = outbounds[0].get("tag") if outbounds and isinstance(outbounds[0], dict) else None
    if not first_outbound_tag or not str(first_outbound_tag).startswith("proxy"):
        report["errors"].append("first outbound must be proxy so unmatched traffic defaults to proxy")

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
