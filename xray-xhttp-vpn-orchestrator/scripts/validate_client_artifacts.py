#!/usr/bin/env python3
"""Validate Xray client artifact manifests and emitted files."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse, parse_qs


PLACEHOLDER_PATTERNS = [
    "YOUR_DOMAIN",
    "UUID_HERE",
    "SERVER_IP",
    "PRIVATE_KEY_HERE",
    "PUBLIC_KEY_HERE",
    "CHANGE_ME",
    "TODO",
]

ALLOWED_COMPAT = {
    "verified_by_tool",
    "syntax_valid_only",
    "evidence_supported",
    "manual_import_required",
    "unsupported",
}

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


def effective_field_rule_keys(rule: dict) -> set[str]:
    return {key for key in EFFECTIVE_FIELD_RULE_KEYS if rule.get(key) not in (None, "", [], {})}


def scan_placeholders(text: str) -> list[str]:
    hits = []
    for token in PLACEHOLDER_PATTERNS:
        if token in text:
            hits.append(token)
    return hits


def validate_vless_uri(text: str) -> list[str]:
    errors = []
    uri = text.strip()
    parsed = urlparse(uri)
    if parsed.scheme != "vless":
        errors.append("scheme is not vless")
    if "@" not in parsed.netloc:
        errors.append("missing uuid@host")
        return errors
    user, hostport = parsed.netloc.rsplit("@", 1)
    if not user:
        errors.append("missing uuid")
    if ":" not in hostport:
        errors.append("missing port")
    else:
        _, port = hostport.rsplit(":", 1)
        if not port.isdigit():
            errors.append("port is not numeric")
    query = parse_qs(parsed.query)
    for key in ("encryption", "security", "type"):
        if key not in query:
            errors.append(f"missing query param {key}")
    if query.get("type", [""])[0] == "xhttp":
        for key in ("path", "host", "mode"):
            if key not in query:
                errors.append(f"missing xhttp query param {key}")
    return errors


def validate_min_yaml(text: str) -> list[str]:
    errors = []
    if not re.search(r"(?m)^proxies:\s*$", text):
        errors.append("missing top-level proxies")
    for key in ("type: vless", "server:", "port:", "uuid:"):
        if key not in text:
            errors.append(f"missing yaml key fragment {key}")
    return errors


def validate_xray_full_client_json(config: dict) -> list[str]:
    errors = []
    if not isinstance(config.get("inbounds"), list) or not config["inbounds"]:
        errors.append("missing inbounds")
    outbounds = config.get("outbounds")
    if not isinstance(outbounds, list) or not outbounds:
        errors.append("missing outbounds")
        return errors
    tags = {outbound.get("tag") for outbound in outbounds if isinstance(outbound, dict)}
    if "direct" not in tags:
        errors.append("missing direct outbound tag")
    if "block" not in tags:
        errors.append("missing block outbound tag")
    if not any(tag and str(tag).startswith("proxy") for tag in tags):
        errors.append("missing proxy outbound tag")
    routing = config.get("routing") or {}
    rules = routing.get("rules")
    if not isinstance(rules, list) or not rules:
        errors.append("missing routing.rules")
        return errors
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict):
            errors.append(f"routing.rules[{index}] must be an object")
            continue
        if rule.get("type", "field") == "field" and not effective_field_rule_keys(rule):
            errors.append(f"routing.rules[{index}] has no effective match fields")

    direct_rules = [rule for rule in rules if isinstance(rule, dict) and rule.get("outboundTag") == "direct"]
    direct_domains = {
        value
        for rule in direct_rules
        for value in (rule.get("domain") or [])
        if isinstance(value, str)
    }
    missing_domain_markers = sorted(REQUIRED_DIRECT_DOMAIN_MARKERS - direct_domains)
    if missing_domain_markers:
        errors.append(f"missing required direct domain markers: {', '.join(missing_domain_markers)}")
    direct_ips = {
        value
        for rule in direct_rules
        for value in (rule.get("ip") or [])
        if isinstance(value, str)
    }
    if "geoip:ru" not in direct_ips:
        errors.append("missing geoip:ru direct routing marker")
    if "geoip:private" not in direct_ips:
        errors.append("missing private direct routing marker")
    first_outbound_tag = outbounds[0].get("tag") if isinstance(outbounds[0], dict) else None
    if not first_outbound_tag or not str(first_outbound_tag).startswith("proxy"):
        errors.append("first outbound must be proxy so unmatched traffic defaults to proxy")
    return errors


def run_optional_tool(command: list[str]) -> dict:
    tool = shutil.which(command[0])
    if not tool:
        return {"status": "tool_unavailable", "command": command, "stdout": "", "stderr": ""}
    proc = subprocess.run([tool, *command[1:]], text=True, capture_output=True, timeout=20)
    return {
        "status": "passed" if proc.returncode == 0 else "failed",
        "command": [tool, *command[1:]],
        "returncode": proc.returncode,
        "stdout": proc.stdout[-4000:],
        "stderr": proc.stderr[-4000:],
    }


def validate_manifest(manifest_path: Path) -> dict:
    base = manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report = {
        "report_version": "vpn-dpi-client-validation.2026-07-07.v1",
        "manifest": str(manifest_path),
        "status": "passed",
        "artifacts": [],
        "tool_checks": [],
        "errors": [],
    }

    if manifest.get("status") == "blocked_missing_facts":
        report["status"] = "failed"
        report["errors"].append({"manifest": "blocked_missing_facts", "missing_facts": manifest.get("missing_facts", [])})
        return report

    for artifact in manifest.get("artifacts", []):
        entry = {"id": artifact.get("id"), "path": artifact.get("path"), "checks": [], "errors": []}
        fmt = artifact.get("format")
        compat = artifact.get("compatibility_status")
        if compat not in ALLOWED_COMPAT:
            entry["errors"].append(f"invalid compatibility_status {compat}")
        if compat == "verified_by_tool":
            entry["errors"].append("verified_by_tool requires external verifier evidence; none attached before validation")

        artifact_path = base / artifact.get("path", "")
        if not artifact_path.exists():
            entry["errors"].append("artifact file missing")
        else:
            text = artifact_path.read_text(encoding="utf-8")
            placeholders = scan_placeholders(text)
            if placeholders:
                entry["errors"].append({"placeholder_tokens": placeholders})
            if fmt == "vless_uri":
                entry["errors"].extend(validate_vless_uri(text))
            elif fmt in ("xray_outbound_json", "sing_box_outbound_json"):
                try:
                    json.loads(text)
                    entry["checks"].append("json_parse_passed")
                except json.JSONDecodeError as exc:
                    entry["errors"].append(f"json parse failed: {exc}")
            elif fmt == "xray_full_client_json":
                try:
                    config = json.loads(text)
                    entry["checks"].append("json_parse_passed")
                    split_errors = validate_xray_full_client_json(config)
                    if split_errors:
                        entry["errors"].extend(split_errors)
                    else:
                        entry["checks"].append("split_routing_shape_passed")
                except json.JSONDecodeError as exc:
                    entry["errors"].append(f"json parse failed: {exc}")
            elif fmt == "clash_mihomo_yaml":
                entry["errors"].extend(validate_min_yaml(text))
            elif fmt == "import_notes":
                entry["checks"].append("notes_present")
            elif fmt == "client_target_matrix":
                try:
                    matrix = json.loads(text)
                    if not matrix.get("identities"):
                        entry["errors"].append("client target matrix has no identities")
                    entry["checks"].append("json_parse_passed")
                except json.JSONDecodeError as exc:
                    entry["errors"].append(f"json parse failed: {exc}")
        if entry["errors"]:
            report["status"] = "failed"
        report["artifacts"].append(entry)

    for artifact in manifest.get("artifacts", []):
        path = base / artifact.get("path", "")
        fmt = artifact.get("format")
        if fmt == "sing_box_outbound_json" and path.exists():
            report["tool_checks"].append(run_optional_tool(["sing-box", "check", "-c", str(path)]))
        if fmt == "clash_mihomo_yaml" and path.exists():
            report["tool_checks"].append(run_optional_tool(["mihomo", "-t", "-f", str(path)]))

    report["tool_summary"] = {
        "passed": sum(1 for check in report["tool_checks"] if check["status"] == "passed"),
        "failed": sum(1 for check in report["tool_checks"] if check["status"] == "failed"),
        "tool_unavailable": sum(1 for check in report["tool_checks"] if check["status"] == "tool_unavailable"),
    }
    if report["tool_summary"]["failed"]:
        report["status"] = "failed"
    elif report["status"] == "passed" and report["tool_summary"]["tool_unavailable"]:
        report["status"] = "passed_static"
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate client artifacts")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    report = validate_manifest(args.manifest)
    out = args.output or (args.manifest.parent / "validation-report.json")
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "report": str(out)}, indent=2))
    return 0 if report["status"] in ("passed", "passed_static") else 1


if __name__ == "__main__":
    raise SystemExit(main())
