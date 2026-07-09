#!/usr/bin/env python3
"""Shared validation helpers for Xray/VLESS/XHTTP operational scripts."""

from __future__ import annotations

import ipaddress
import json
import re
import uuid
from pathlib import Path
from typing import Any


PLACEHOLDER_TOKENS = (
    "YOUR_DOMAIN",
    "UUID_HERE",
    "SERVER_IP",
    "PRIVATE_KEY_HERE",
    "PUBLIC_KEY_HERE",
    "CHANGE_ME",
    "CHANGEME",
    "TODO",
    "TBD",
    "REPLACE_ME",
    "example.com",
    "example.org",
    "example.net",
    ".invalid",
)

SECRET_FIELD_HINTS = (
    "uuid",
    "id",
    "password",
    "token",
    "secret",
    "private_key",
    "key_file_content",
    "subscription",
    "uri",
)

DOMAIN_RE = re.compile(r"^(?=.{1,253}$)([A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$")


class FactError(Exception):
    """Raised when structured facts are missing or unsafe."""

    def __init__(self, status: str, messages: list[str]) -> None:
        self.status = status
        self.messages = messages
        super().__init__(f"{status}: " + "; ".join(messages))


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def missing_required(data: dict[str, Any], required: list[str]) -> list[str]:
    return [key for key in required if data.get(key) in (None, "", [], {})]


def flatten_values(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    if isinstance(value, dict):
        rows: list[tuple[str, Any]] = []
        for key, child in value.items():
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            rows.extend(flatten_values(child, child_prefix))
        return rows
    if isinstance(value, list):
        rows = []
        for index, child in enumerate(value):
            rows.extend(flatten_values(child, f"{prefix}[{index}]"))
        return rows
    return [(prefix, value)]


def placeholder_hits(value: Any) -> list[dict[str, str]]:
    hits: list[dict[str, str]] = []
    for path, leaf in flatten_values(value):
        if leaf is None:
            continue
        text = str(leaf)
        for token in PLACEHOLDER_TOKENS:
            if token in text:
                hits.append({"path": path, "token": token})
    return hits


def reject_placeholders(value: Any, *, allow_fixture: bool = False) -> None:
    hits = placeholder_hits(value)
    if hits and not allow_fixture:
        messages = [f"{hit['path']} contains {hit['token']}" for hit in hits]
        raise FactError("blocked_placeholder_values", messages)


def validate_domain(value: str, field: str = "domain") -> None:
    if not DOMAIN_RE.match(value):
        raise FactError("blocked_invalid_fact", [f"{field} is not a valid FQDN: {value!r}"])


def validate_public_ip(value: str, field: str = "public_ipv4") -> None:
    try:
        ip = ipaddress.ip_address(value)
    except ValueError as exc:
        raise FactError("blocked_invalid_fact", [f"{field} is not an IP address: {value!r}"]) from exc
    if ip.is_private or ip.is_loopback or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
        raise FactError("blocked_invalid_fact", [f"{field} is not a public IP address: {value!r}"])


def validate_uuid(value: str, field: str = "uuid") -> str:
    try:
        parsed = uuid.UUID(str(value))
    except ValueError as exc:
        raise FactError("blocked_invalid_fact", [f"{field} is not a valid UUID"]) from exc
    return str(parsed)


def redacted_value(key_path: str, value: Any) -> Any:
    key = key_path.lower()
    text = str(value)
    if any(hint in key for hint in SECRET_FIELD_HINTS):
        if "email" in key:
            return value
        if len(text) <= 8:
            return "<redacted>"
        return f"{text[:4]}...{text[-4:]}"
    return value


def redact_tree(value: Any, prefix: str = "") -> Any:
    if isinstance(value, dict):
        return {key: redact_tree(child, f"{prefix}.{key}" if prefix else str(key)) for key, child in value.items()}
    if isinstance(value, list):
        return [redact_tree(child, f"{prefix}[{index}]") for index, child in enumerate(value)]
    return redacted_value(prefix, value)


def block_report(status: str, messages: list[str], out_path: Path | None = None) -> dict[str, Any]:
    report = {"status": status, "messages": messages}
    if out_path:
        write_json(out_path, report)
    return report
