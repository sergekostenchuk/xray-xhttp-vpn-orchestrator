#!/usr/bin/env python3
"""Validate sanitized Xray/VLESS/XHTTP endpoint inventory files."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from xhttp_facts import FactError, load_json, reject_placeholders, validate_domain, validate_public_ip, write_json


REQUIRED_ENDPOINT_FIELDS = [
    "endpoint_id",
    "fqdn",
    "region",
    "server_id",
    "transport",
    "port",
    "reverse_proxy",
    "xray_version",
    "xhttp",
    "status",
]

VALID_XHTTP_MODES = {"auto", "packet-up", "stream-up", "stream-one"}


def validate_endpoint(endpoint: dict[str, Any], index: int, *, allow_fixture: bool = False) -> list[str]:
    errors: list[str] = []
    prefix = f"endpoints[{index}]"
    for field in REQUIRED_ENDPOINT_FIELDS:
        if endpoint.get(field) in (None, "", [], {}):
            errors.append(f"{prefix}.{field} missing")

    try:
        if endpoint.get("fqdn"):
            validate_domain(str(endpoint["fqdn"]), f"{prefix}.fqdn")
        if endpoint.get("public_ipv4") and not allow_fixture:
            validate_public_ip(str(endpoint["public_ipv4"]), f"{prefix}.public_ipv4")
    except FactError as exc:
        errors.extend(exc.messages)

    if endpoint.get("transport") != "xhttp":
        errors.append(f"{prefix}.transport must be xhttp")
    if int(endpoint.get("port") or 0) not in range(1, 65536):
        errors.append(f"{prefix}.port must be 1..65535")

    xhttp = endpoint.get("xhttp") or {}
    for field in ("path", "mode", "host"):
        if not xhttp.get(field):
            errors.append(f"{prefix}.xhttp.{field} missing")
    if xhttp.get("mode") and xhttp["mode"] not in VALID_XHTTP_MODES:
        errors.append(f"{prefix}.xhttp.mode invalid: {xhttp['mode']}")

    emails = []
    for user_index, user in enumerate(endpoint.get("users") or []):
        email = user.get("email") if isinstance(user, dict) else None
        if not email:
            errors.append(f"{prefix}.users[{user_index}].email missing")
            continue
        emails.append(email)
    duplicates = sorted({email for email in emails if emails.count(email) > 1})
    for email in duplicates:
        errors.append(f"{prefix}.users duplicate email: {email}")
    if endpoint.get("status") == "client_ready" and not emails:
        errors.append(f"{prefix}.users required for client_ready endpoint")

    checks = endpoint.get("checks") or {}
    if endpoint.get("status") in ("server_active", "client_ready"):
        required_checks = ["xray_config_test", "nginx_test", "https_fallback"]
        if endpoint.get("status") == "client_ready":
            required_checks.append("client_smoke")
        for check in required_checks:
            if checks.get(check) not in ("passed", "ok", True):
                errors.append(f"{prefix}.checks.{check} not passed for active endpoint")
    return errors


def validate_inventory(packet: dict[str, Any]) -> dict[str, Any]:
    allow_fixture = bool(packet.get("fixture_mode") or packet.get("allow_test_fixtures"))
    report = {
        "report_version": "xray-xhttp-endpoint-inventory.2026-07-09.v1",
        "status": "passed",
        "endpoint_count": 0,
        "errors": [],
        "warnings": [],
    }
    try:
        reject_placeholders(packet, allow_fixture=allow_fixture)
    except FactError as exc:
        report["errors"].extend(exc.messages)

    endpoints = packet.get("endpoints")
    if not isinstance(endpoints, list) or not endpoints:
        report["errors"].append("endpoints must be a non-empty list")
        endpoints = []
    report["endpoint_count"] = len(endpoints)

    seen_ids: set[str] = set()
    for index, endpoint in enumerate(endpoints):
        if not isinstance(endpoint, dict):
            report["errors"].append(f"endpoints[{index}] must be object")
            continue
        endpoint_id = str(endpoint.get("endpoint_id", ""))
        if endpoint_id in seen_ids:
            report["errors"].append(f"duplicate endpoint_id: {endpoint_id}")
        seen_ids.add(endpoint_id)
        report["errors"].extend(validate_endpoint(endpoint, index, allow_fixture=allow_fixture))

    if report["errors"]:
        report["status"] = "failed"
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate sanitized Xray/XHTTP endpoint inventory")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = validate_inventory(load_json(args.input))
    output = args.output or args.input.with_suffix(".validation.json")
    write_json(output, report)
    print(f"{report['status']}: {output}")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
