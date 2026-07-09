#!/usr/bin/env python3
"""Plan or apply Cloudflare DNS records for Xray/XHTTP endpoint FQDNs."""

from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from xhttp_facts import FactError, load_json, reject_placeholders, validate_domain, validate_public_ip, write_json


API_BASE = "https://api.cloudflare.com/client/v4"


def api_request(method: str, path: str, token: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{API_BASE}{path}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Cloudflare API {method} {path} failed: {exc.code} {payload}") from exc


def validate_packet(packet: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    required = ["zone_id", "fqdn", "type", "content"]
    for field in required:
        if packet.get(field) in (None, ""):
            errors.append(f"{field} missing")
    try:
        reject_placeholders(packet)
        if packet.get("fqdn"):
            validate_domain(str(packet["fqdn"]), "fqdn")
        if packet.get("type") == "A" and packet.get("content"):
            validate_public_ip(str(packet["content"]), "content")
    except FactError as exc:
        errors.extend(exc.messages)
    if packet.get("type") not in ("A", "AAAA", "CNAME", "TXT"):
        errors.append("type must be A, AAAA, CNAME, or TXT")
    return errors


def _domain_in_zone(fqdn: str, zone_name: str) -> bool:
    fqdn = fqdn.rstrip(".").lower()
    zone_name = zone_name.rstrip(".").lower()
    return fqdn == zone_name or fqdn.endswith(f".{zone_name}")


def validate_authority(packet: dict[str, Any], authority: dict[str, Any] | None) -> list[str]:
    if not authority:
        return ["authority packet missing"]
    errors: list[str] = []
    if authority.get("provider") != "cloudflare":
        errors.append("authority.provider must be cloudflare")
    if authority.get("authoritative") is not True:
        errors.append("authority.authoritative must be true")
    if authority.get("zone_id") != packet.get("zone_id"):
        errors.append("authority.zone_id must match record zone_id")
    zone_name = authority.get("zone_name") or authority.get("zone") or authority.get("fqdn")
    if not zone_name:
        errors.append("authority.zone_name missing")
    else:
        try:
            validate_domain(str(zone_name), "authority.zone_name")
        except FactError as exc:
            errors.extend(exc.messages)
        if packet.get("fqdn") and not _domain_in_zone(str(packet["fqdn"]), str(zone_name)):
            errors.append("record fqdn is outside authority.zone_name")
    if not authority.get("checked_at") and not authority.get("evidence"):
        errors.append("authority checked_at or evidence missing")
    return errors


def plan_or_apply(packet: dict[str, Any], apply: bool, token_env: str, authority: dict[str, Any] | None = None) -> dict[str, Any]:
    errors = validate_packet(packet)
    authority = authority or packet.get("authority")
    authority_errors = validate_authority(packet, authority)
    report: dict[str, Any] = {
        "report_version": "xray-xhttp-cloudflare-dns.2026-07-09.v1",
        "mode": "apply" if apply else "dry_run",
        "status": "planned",
        "errors": errors,
        "authority_status": "passed" if not authority_errors else "missing_or_invalid",
        "authority_errors": authority_errors,
        "record": {
            "type": packet.get("type"),
            "name": packet.get("fqdn"),
            "content": packet.get("content"),
            "ttl": packet.get("ttl", 1),
            "proxied": bool(packet.get("proxied", False)),
        },
        "api_result": None,
    }
    if errors:
        report["status"] = "blocked_invalid_input"
        return report
    if not apply:
        return report
    if authority_errors:
        report["status"] = "blocked_missing_authority" if authority_errors == ["authority packet missing"] else "blocked_invalid_authority"
        report["errors"].extend(authority_errors)
        return report

    token = os.environ.get(token_env)
    if not token:
        report["status"] = "blocked_missing_token"
        report["errors"].append(f"environment variable {token_env} is not set")
        return report

    zone_id = packet["zone_id"]
    name = packet["fqdn"]
    record_type = packet["type"]
    list_result = api_request("GET", f"/zones/{zone_id}/dns_records?type={record_type}&name={name}", token)
    existing = list_result.get("result") or []
    body = report["record"]
    if existing:
        record_id = existing[0]["id"]
        result = api_request("PUT", f"/zones/{zone_id}/dns_records/{record_id}", token, body)
        report["api_result"] = {"operation": "update", "success": result.get("success"), "id": record_id}
    else:
        result = api_request("POST", f"/zones/{zone_id}/dns_records", token, body)
        created = result.get("result") or {}
        report["api_result"] = {"operation": "create", "success": result.get("success"), "id": created.get("id")}
    report["status"] = "applied" if report["api_result"].get("success") else "failed"
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Plan or apply Cloudflare DNS records")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--authority-packet", type=Path, help="DNS authority proof required for --apply.")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--token-env", default="CLOUDFLARE_API_TOKEN")
    args = parser.parse_args()
    authority = load_json(args.authority_packet) if args.authority_packet else None
    report = plan_or_apply(load_json(args.input), apply=args.apply, token_env=args.token_env, authority=authority)
    output = args.output or args.input.with_suffix(".cloudflare-dns.json")
    write_json(output, report)
    print(f"{report['status']}: {output}")
    return 0 if report["status"] in ("planned", "applied") else 1


if __name__ == "__main__":
    raise SystemExit(main())
